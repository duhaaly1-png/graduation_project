"""Internal, additive instructor lecture ingestion. Runs in the existing AI process."""
import hashlib
import hmac
import io
import logging
import re
import threading
from pathlib import Path
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from .rag.config import SERVICE_KEY_FILE

MAX_BYTES = 25 * 1024 * 1024
MAX_PAGES = 300
MAX_CHUNKS = 2000
KEY_FILE = SERVICE_KEY_FILE
router = APIRouter(include_in_schema=False)
lock = threading.Lock()
_resources = None
log = logging.getLogger(__name__)


def validated(code, filename, data):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', code):
        raise ValueError('Invalid official course code')
    if not filename or len(filename) > 150 or filename != Path(filename).name or re.search(r'[<>:"/\\|?*\x00-\x1f]', filename):
        raise ValueError('Invalid PDF filename')
    if not filename.lower().endswith('.pdf') or not data.startswith(b'%PDF-'):
        raise ValueError('Only PDF files are supported')
    if len(data) > MAX_BYTES:
        raise ValueError('PDF exceeds 25 MB')


def prepare(code, title, filename, data, chunker):
    from pypdf import PdfReader
    validated(code, filename, data)
    digest = hashlib.sha256(data).hexdigest()
    source = f'instructor_uploads/{code}/{digest}/{filename}'
    docs, metas, ids = [], [], []
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted or len(reader.pages) > MAX_PAGES:
            raise ValueError('Encrypted PDF or more than 300 pages')
        for page_no, page in enumerate(reader.pages, 1):
            for n, chunk in enumerate(chunker(page.extract_text() or '')):
                if not isinstance(chunk, str):
                    raise RuntimeError('Existing chunker returned incompatible data')
                if not chunk.strip():
                    continue
                docs.append(chunk)
                metas.append(dict(source=source, type='lecture', document_type='lecture', course_code=code,
                                  course_name=title, page=page_no, chunk_index=n, upload_sha256=digest))
                ids.append(hashlib.sha256(f'unimate-upload-v1|{code}|{digest}|{page_no}|{n}'.encode()).hexdigest())
                if len(docs) > MAX_CHUNKS:
                    raise ValueError('Lecture exceeds 2000 text chunks')
    except (ValueError, RuntimeError):
        raise
    except Exception as exc:
        raise ValueError('PDF could not be read') from exc
    if not docs:
        raise ValueError('No readable text found; scanned PDFs require OCR first')
    return digest, docs, metas, ids


def resources():
    global _resources
    if _resources is None:
        import chromadb
        from sentence_transformers import SentenceTransformer
        from .rag.config import CHROMA_DIR, COLLECTION_NAME, EMBEDDING_MODEL, KNOWLEDGE_BASE_DIR
        from .rag.ingest import chunk_text
        if not (Path(CHROMA_DIR) / 'chroma.sqlite3').is_file():
            raise RuntimeError('Existing lecture index is missing')
        client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        collection = client.get_collection(name=COLLECTION_NAME)  # never create an empty index
        if collection.count() == 0:
            raise RuntimeError('Existing lecture index is empty')
        encoder = SentenceTransformer(EMBEDDING_MODEL, device='cpu')
        _resources = (collection, encoder, Path(KNOWLEDGE_BASE_DIR), chunk_text)
    return _resources


def ingest(code, title, filename, data, collection, encoder, root, chunker):
    digest, docs, metas, ids = prepare(code, title, filename, data, chunker)
    # The course + content digest is the identity, independent of filename.
    old = set(collection.get(ids=ids, include=[])['ids'])
    if old:
        if old == set(ids):
            prior = collection.get(ids=[ids[0]], include=['metadatas'])['metadatas'][0]
            source = str(prior.get('source', ''))
            prefix = f'instructor_uploads/{code}/{digest}/'
            if not source.startswith(prefix):
                raise RuntimeError('Existing upload metadata is inconsistent')
            prior_name = source[len(prefix):]
            validated(code, prior_name, data)
            prior_path = root / 'instructor_uploads' / code / digest / prior_name
            if not prior_path.is_file() or hashlib.sha256(prior_path.read_bytes()).hexdigest() != digest:
                raise RuntimeError('Existing upload PDF is missing or changed')
            return dict(course_code=code, filename=prior_name, chunks_indexed=len(ids), already_indexed=True)
        raise RuntimeError('Partial previous upload found; manual recovery required')
    target = root / 'instructor_uploads' / code / digest / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise RuntimeError('Upload file already exists without a complete index')
    # Embed before writing, using the existing collection and same embedding model.
    embeddings = encoder.encode(docs, batch_size=32, show_progress_bar=False).tolist()
    sample = collection.get(limit=1, include=['embeddings'])['embeddings']
    if len(sample) != 1 or len(sample[0]) != len(embeddings[0]):
        raise RuntimeError('Embedding dimension does not match existing index')
    with target.open('xb') as f:
        f.write(data)
    try:
        collection.add(ids=ids, documents=docs, metadatas=metas, embeddings=embeddings)
        if set(collection.get(ids=ids, include=[])['ids']) != set(ids):
            raise RuntimeError('Incomplete index write')
    except Exception:
        # Delete only IDs that did not exist before this operation, never old lecture chunks.
        try:
            collection.delete(ids=ids)
            target.unlink(missing_ok=True)
        except Exception:
            log.exception('Upload cleanup failed; preserve checkpoint and investigate')
        raise
    return dict(course_code=code, filename=filename, chunks_indexed=len(ids), already_indexed=False)


def ingest_locked(code, title, filename, data):
    if not lock.acquire(blocking=False):
        raise HTTPException(409, 'Another lecture is being indexed')
    try:
        result = ingest(code, title, filename, data, *resources())
        if result.get('already_indexed') is True:
            raise HTTPException(409, 'This PDF is already indexed for this course. Duplicate upload rejected.')
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        log.exception('Lecture indexing failed')
        raise HTTPException(503, 'Lecture indexing failed; check AI terminal') from exc
    finally:
        lock.release()


@router.post('/internal/instructor/lecture')
async def internal_upload(request: Request):
    try:
        key = KEY_FILE.read_text(encoding='utf-8').strip()
    except OSError:
        raise HTTPException(503, 'Internal service unavailable')
    supplied = request.headers.get('X-Service-Key', '')
    if not key or not hmac.compare_digest(key.encode(), supplied.encode()):
        raise HTTPException(403, 'Internal access denied')
    code = unquote(request.headers.get('X-Course-Code', ''))
    title = unquote(request.headers.get('X-Course-Title', ''))
    filename = unquote(request.headers.get('X-Lecture-Filename', ''))
    if not title or len(title) > 300:
        raise HTTPException(400, 'Invalid course title')
    data = bytearray()
    async for block in request.stream():
        data.extend(block)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, 'PDF exceeds 25 MB')
    try:
        validated(code, filename, data)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return await run_in_threadpool(ingest_locked, code, title, filename, bytes(data))
