import csv
import hashlib
import json

import chromadb
from pypdf import PdfReader
from sentence_transformers import SentenceTransformer

from .config import (
    CHROMA_DIR,
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    COLLECTION_NAME,
    COURSE_FOLDERS,
    EMBEDDING_MODEL,
    KNOWLEDGE_BASE_DIR,
)


def chunk_text(text, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """Split text into overlapping chunks."""
    text = (text or "").strip()
    if not text:
        return []

    chunks = []
    step = chunk_size - overlap
    for start in range(0, len(text), step):
        chunk = text[start:start + chunk_size].strip()
        if chunk:
            chunks.append(chunk)
    return chunks


def process_csv_file(path):
    """Convert legacy course CSV rows into structured text chunks."""
    documents = []
    with open(path, mode="r", encoding="utf-8-sig", errors="ignore") as file:
        reader = csv.DictReader(file)

        for index, row in enumerate(reader):
            course_code = str(row.get("course_code", "") or "").strip()
            course_title = str(row.get("course_title", "") or "").strip()
            college_name = str(row.get("college_name", "") or "").strip()
            department_name = str(row.get("department_name", "") or "").strip()
            program_name = str(row.get("program_name", "") or "").strip()
            credit_hours = str(row.get("credit_hours", "") or "").strip()
            course_type = str(row.get("course_type", "") or "").strip()
            is_required = str(row.get("is_required", "") or "").strip()
            prerequisites = str(row.get("prerequisites", "") or "None").strip()
            course_url = str(row.get("course_url", "") or "").strip()

            content = (
                f"Course Details: {course_code} {course_title}. "
                f"Offered under {department_name} ({program_name}) at {college_name}. "
                f"It is a {credit_hours}-credit hour course ({course_type}). "
                f"Requirement Status: "
                f"{'Required' if is_required.lower() in ['true', 'yes', '1'] else 'Elective'}. "
                f"Prerequisites: {prerequisites}. More info: {course_url}"
            )

            documents.append({
                "chunk": content,
                "metadata": {
                    "source": str(path.relative_to(KNOWLEDGE_BASE_DIR)),
                    "type": "course",
                    "course_code": course_code,
                    "chunk_index": index,
                },
            })

    return documents


def process_json_file(path):
    """Convert university hierarchy JSON into descriptive chunks."""
    documents = []
    with open(path, mode="r", encoding="utf-8") as file:
        data = json.load(file)

    university = data.get("university", "University")
    documents.append({
        "chunk": (
            f"University Overview: {university}. "
            f"Website: {data.get('website', '')}"
        ),
        "metadata": {
            "source": str(path.relative_to(KNOWLEDGE_BASE_DIR)),
            "type": "overview",
        },
    })

    for college in data.get("colleges", []):
        college_name = college.get("name", "")
        dean = college.get("dean", "Not specified")
        description = college.get("description", "")

        documents.append({
            "chunk": (
                f"College: {college_name} | Dean: {dean} | "
                f"Description: {description}"
            ),
            "metadata": {
                "source": str(path.relative_to(KNOWLEDGE_BASE_DIR)),
                "type": "college",
            },
        })

        for department in college.get("departments", []):
            department_name = department.get("name", "")
            director = department.get("director", dean)
            department_description = department.get("description", "")
            course_count = department.get("course_count", 0)

            documents.append({
                "chunk": (
                    f"Department / Program: {department_name} under {college_name}. "
                    f"Director: {director}. Total Courses: {course_count}. "
                    f"Description: {department_description}"
                ),
                "metadata": {
                    "source": str(path.relative_to(KNOWLEDGE_BASE_DIR)),
                    "type": "department",
                    "department": department_name,
                },
            })

    return documents


def _course_metadata_for_pdf(path):
    """
    Resolve course details from the immediate parent folder.

    Example:
      knowledge_base/web programming/week1.pdf
      -> course_code='00204N', course_name='Web Programming'
    """
    folder_name = path.parent.name.strip().casefold()
    return COURSE_FOLDERS.get(folder_name)


def process_pdf_file(path):
    """Extract a course PDF into chunks tagged as lecture material."""
    course = _course_metadata_for_pdf(path)

    if not course:
        print(
            f"Skipping PDF without a COURSE_FOLDERS mapping: "
            f"{path.relative_to(KNOWLEDGE_BASE_DIR)}"
        )
        return []

    course_code = str(course["course_code"]).strip()
    course_name = str(course["course_name"]).strip()

    documents = []
    try:
        reader = PdfReader(str(path))

        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""

            for chunk_index, chunk in enumerate(chunk_text(page_text)):
                documents.append({
                    "chunk": chunk,
                    "metadata": {
                        "source": str(path.relative_to(KNOWLEDGE_BASE_DIR)),
                        "type": "lecture",
                        "document_type": "lecture",
                        "course_code": course_code,
                        "course_name": course_name,
                        "page": page_number,
                        "chunk_index": chunk_index,
                    },
                })

    except Exception as exc:
        print(f"Could not read PDF {path.name}: {exc}")

    if not documents:
        print(
            f"WARNING: No extractable text found in {path.name}. "
            "If it is a scanned PDF, it needs OCR first."
        )

    return documents


def load_documents():
    """Load supported knowledge-base files recursively."""
    documents = []
    KNOWLEDGE_BASE_DIR.mkdir(parents=True, exist_ok=True)

    for path in sorted(KNOWLEDGE_BASE_DIR.rglob("*")):
        if not path.is_file():
            continue

        extension = path.suffix.lower()
        source_name = str(path.relative_to(KNOWLEDGE_BASE_DIR))

        if extension in {".txt", ".md"}:
            try:
                content = path.read_text(encoding="utf-8").strip()
                for index, chunk in enumerate(chunk_text(content)):
                    documents.append({
                        "chunk": chunk,
                        "metadata": {
                            "source": source_name,
                            "type": "notes",
                            "chunk_index": index,
                        },
                    })
            except Exception as exc:
                print(f"Skipping text file {path.name}: {exc}")

        elif extension == ".csv":
            try:
                documents.extend(process_csv_file(path))
            except Exception as exc:
                print(f"Skipping CSV file {path.name}: {exc}")

        elif extension == ".json":
            try:
                documents.extend(process_json_file(path))
            except Exception as exc:
                print(f"Skipping JSON file {path.name}: {exc}")

        elif extension == ".pdf":
            pdf_documents = process_pdf_file(path)
            documents.extend(pdf_documents)
            print(
                f"Processed lecture PDF: {source_name} "
                f"({len(pdf_documents)} chunks)"
            )

    return documents


def ingest_knowledge_base():
    """Embed and upsert all supported knowledge-base chunks."""
    print("Initializing ChromaDB and multilingual embedding model...")

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=None,
    )
    encoder = SentenceTransformer(EMBEDDING_MODEL, device="cpu")

    all_documents = load_documents()
    if not all_documents:
        raise RuntimeError(
            f"No valid documents found in {KNOWLEDGE_BASE_DIR}"
        )

    print(f"Found {len(all_documents)} chunks.")
    batch_size = 64

    for start in range(0, len(all_documents), batch_size):
        batch = all_documents[start:start + batch_size]

        ids = []
        texts = []
        metadatas = []

        for item in batch:
            text = item["chunk"]
            metadata = item["metadata"]
            source = metadata.get("source", "unknown")
            course_code = metadata.get("course_code", "")
            page = metadata.get("page", "")
            chunk_index = metadata.get("chunk_index", "")

            stable_key = (
                f"{source}|{course_code}|{page}|{chunk_index}|{text}"
            )
            document_id = hashlib.sha256(
                stable_key.encode("utf-8")
            ).hexdigest()

            ids.append(document_id)
            texts.append(text)
            metadatas.append(metadata)

        embeddings = encoder.encode(
            texts,
            batch_size=32,
            show_progress_bar=False,
        ).tolist()

        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )

        print(
            f"Indexed {min(start + len(batch), len(all_documents))}/"
            f"{len(all_documents)} chunks"
        )

    print("Ingestion completed.")
    print(f"Collection: {COLLECTION_NAME}")
    print(f"Total records currently in collection: {collection.count()}")


if __name__ == "__main__":
    ingest_knowledge_base()
