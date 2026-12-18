# UniMate AI Backend

Independent AI service integrated with the UniMate platform.

## Architecture

- Main FastAPI backend: port 8001
- AI FastAPI backend: port 8002
- Ollama: port 11434
- PostgreSQL: port 5432

## AI Features

- Retrieval-Augmented Generation (RAG)
- Course-specific lecture retrieval
- Multilingual sentence embeddings
- Qwen 2.5 3B Instruct
- English and Arabic academic answers
- Lecture source references
- Instructor lecture ingestion
- Student course materials
- Internal service authentication

## Environment

Python 3.12 is the verified AI runtime.

requirements.txt records the working Machine A dependencies,
including CPU PyTorch. Fresh installation on another machine
must be verified separately.

## Configuration

Copy .env.example to .env and configure local storage paths.

Both backends must use the same internal service key file.
Configure UNIMATE_AI_KEY_FILE in Backend/.env as well.

AI_SERVICE_URL in Backend/.env defaults to
http://127.0.0.1:8002.

The main backend manages PostgreSQL access.

## Run

From AI_Backend, using the configured Python environment:

python -m uvicorn backend.ai_service:app --host 127.0.0.1 --port 8002

Ollama must already be running with the required model.

## Storage

Model files, private credentials, uploaded lectures, ChromaDB
indexes, caches and virtual environments are not committed.

Provision approved lecture data and its corresponding index
separately on each machine.

## Known Improvements

- Profile inference latency.
- Improve completion length and bilingual answer quality.
- Verify fresh installation and GPU behavior on Machine B.
