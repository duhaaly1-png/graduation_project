import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

KNOWLEDGE_BASE_DIR = PROJECT_ROOT / os.getenv(
    "RAG_KNOWLEDGE_DIR", "knowledge_base"
)
CHROMA_DIR = PROJECT_ROOT / os.getenv(
    "RAG_CHROMA_DIR", "data/chroma_db/unimate_lectures_v1"
)

SERVICE_KEY_FILE = PROJECT_ROOT / os.getenv(
    "UNIMATE_AI_KEY_FILE", "internal_service.key"
)
COLLECTION_NAME = "unimate_educational_lectures_v1"

EMBEDDING_MODEL = (
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)

TOP_K = int(os.getenv("RAG_TOP_K", "4"))
CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", "600"))
CHUNK_OVERLAP = int(os.getenv("RAG_CHUNK_OVERLAP", "120"))

# Map each course folder inside knowledge_base to its official course details.
# Keep course codes as strings so leading zeroes are preserved.
COURSE_FOLDERS = {
    "web programming": {
        "course_code": "00204N",
        "course_name": "Web Programming",
    },

    # Add the second course here after confirming its exact code and name:
    # "second course folder": {
    #     "course_code": "00XXX",
    #     "course_name": "Second Course Name",
    # },
}

LECTURE_FALLBACK = (
    "The requested information is not available in the lecture content."
)

if CHUNK_SIZE <= 0:
    raise ValueError("RAG_CHUNK_SIZE must be positive")

if not 0 <= CHUNK_OVERLAP < CHUNK_SIZE:
    raise ValueError(
        "RAG_CHUNK_OVERLAP must be non-negative and smaller than RAG_CHUNK_SIZE"
    )
