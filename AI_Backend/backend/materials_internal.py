"""Read-only access to successfully indexed instructor-uploaded PDFs."""
import hashlib
import hmac
import re
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request, Response
from .lecture_ingestion import KEY_FILE, MAX_BYTES, lock

router = APIRouter(prefix='/internal/materials', include_in_schema=False)
CODE = re.compile(r'[A-Za-z0-9_-]{1,40}')
DIGEST = re.compile(r'[a-f0-9]{64}')


def authorize(request):
    try:
        key = KEY_FILE.read_text(encoding='utf-8').strip()
    except OSError:
        raise HTTPException(503, 'Internal service unavailable')
    if not key or not hmac.compare_digest(key.encode(), request.headers.get('X-Service-Key', '').encode()):
        raise HTTPException(403, 'Internal access denied')


def checked_path(root, code, digest, source):
    if not CODE.fullmatch(code) or not DIGEST.fullmatch(digest):
        raise ValueError('Invalid material identifier')
    prefix = f'instructor_uploads/{code}/{digest}/'
    if not isinstance(source, str) or not source.startswith(prefix):
        raise ValueError('Invalid source')
    name = source[len(prefix):]
    if not name or len(name) > 150 or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or not name.lower().endswith('.pdf'):
        raise ValueError('Invalid filename')
    target = root.resolve() / 'instructor_uploads' / code / digest / name
    if target.resolve() != target or not target.is_file():
        raise ValueError('File missing or linked')
    size = target.stat().st_size
    if not 0 < size <= MAX_BYTES:
        raise ValueError('Invalid file size')
    return target, name, size


def list_records(collection, root, code):
    if not CODE.fullmatch(code):
        raise HTTPException(400, 'Invalid course code')
    filters = {'$and':[{'course_code':code}, {'document_type':'lecture'}, {'upload_sha256':{'$ne':''}}]}
    data = collection.get(where=filters, include=['metadatas'])
    grouped = {}
    invalid = set()
    for meta in data.get('metadatas') or []:
        if not isinstance(meta, dict) or meta.get('course_code') != code or meta.get('document_type') != 'lecture':
            continue
        digest = meta.get('upload_sha256')
        if not isinstance(digest,str) or not DIGEST.fullmatch(digest):
            continue
        source = meta.get('source')
        if digest not in grouped:
            grouped[digest] = [source, 0]
        elif grouped[digest][0] != source:
            invalid.add(digest)
        grouped[digest][1] += 1
    records = []
    for digest,(source,count) in grouped.items():
        if digest in invalid:
            continue
        try:
            path,name,size = checked_path(root,code,digest,source)
        except (ValueError,OSError):
            continue
        records.append(dict(id=digest,filename=name,size_bytes=size,chunks=count))
    return sorted(records,key=lambda r:(r['filename'].casefold(),r['id']))


def resources():
    import chromadb
    from .rag.config import CHROMA_DIR, COLLECTION_NAME, KNOWLEDGE_BASE_DIR
    if not (Path(CHROMA_DIR)/'chroma.sqlite3').is_file():
        raise HTTPException(503,'Existing lecture index unavailable')
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return client.get_collection(name=COLLECTION_NAME), Path(KNOWLEDGE_BASE_DIR)


@router.get('/{code}')
def list_materials(code: str, request: Request):
    authorize(request)
    if not lock.acquire(blocking=False):
        raise HTTPException(409,'Lecture indexing in progress; retry')
    try:
        collection,root = resources()
        return {'materials':list_records(collection,root,code)}
    finally:
        lock.release()


@router.get('/{code}/{digest}')
def download(code: str, digest: str, request: Request):
    authorize(request)
    if not DIGEST.fullmatch(digest):
        raise HTTPException(404,'Material not found')
    if not lock.acquire(blocking=False):
        raise HTTPException(409,'Lecture indexing in progress; retry')
    try:
        collection,root = resources()
        record = next((r for r in list_records(collection,root,code) if r['id']==digest),None)
        if record is None:
            raise HTTPException(404,'Material not found')
        source = f'instructor_uploads/{code}/{digest}/{record["filename"]}'
        path,_,_ = checked_path(root,code,digest,source)
        with path.open('rb') as f:
            content = f.read(MAX_BYTES+1)
        if len(content)>MAX_BYTES or hashlib.sha256(content).hexdigest()!=digest or not content.startswith(b'%PDF-'):
            raise HTTPException(409,'Stored PDF failed integrity verification')
        return Response(content,media_type='application/pdf',headers={'Cache-Control':'no-store'})
    finally:
        lock.release()
