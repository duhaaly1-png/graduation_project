# UniMate AI Backend

The chatbot uses two local FastAPI services, Ollama, PostgreSQL, and the Flutter client:

- Main UniMate API: `http://127.0.0.1:8001` (authentication, student data, chatbot routes)
- AI service: `http://127.0.0.1:8002` (chat, RAG, lecture ingestion)
- Ollama: `http://127.0.0.1:11434`

## Prerequisites

- Python 3.12 is the runtime used for the AI service.
- PostgreSQL with the UniMate schema and a student account. The repository does not bootstrap the full database schema or ship student records.
- Ollama installed and running. Pull the model with `ollama pull qwen2.5:3b-instruct`.
- Flutter SDK for the mobile/web client.

## Configure the two services

From the repository root, create local environment files:

```powershell
Copy-Item Backend/.env.example Backend/.env
Copy-Item AI_Backend/.env.example AI_Backend/.env
```

Set the PostgreSQL values and a unique `JWT_SECRET_KEY` in `Backend/.env`. The defaults route the services through ports 8001 and 8002.

Create one shared service key under `AI_Backend`. Keep this file private and do not commit it:

```powershell
Set-Location AI_Backend
python -c "import secrets; from pathlib import Path; Path('internal_service.key').write_text(secrets.token_urlsafe(32), encoding='utf-8')"
Set-Location ..
```

Both services read that same key. `.gitignore` excludes the key, local environment files, virtual environments, RAG index, and lecture files.

## Install and run

Install the main API requirements and start port 8001 in one terminal:

```powershell
python -m venv Backend/.venv
./Backend/.venv/Scripts/Activate.ps1
python -m pip install -r Backend/requirements.txt
Set-Location Backend
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8001
```

Install the AI requirements and start port 8002 in a second terminal:

```powershell
python -m venv AI_Backend/.venv
./AI_Backend/.venv/Scripts/Activate.ps1
python -m pip install -r AI_Backend/requirements.txt
Set-Location AI_Backend
python -m uvicorn backend.ai_service:app --host 127.0.0.1 --port 8002
```

Leave Ollama running in the background. In a third terminal, run the Flutter app from the repository root:

```powershell
flutter pub get
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8001
```

For Android Emulator, use `--dart-define=API_BASE_URL=http://10.0.2.2:8001`. For a physical device, use the host computer's LAN address and configure the main API to listen on that interface.

## Lecture-grounded answers

Private lecture PDFs and the generated ChromaDB index are not stored in Git. Put approved, text-readable PDFs in `AI_Backend/knowledge_base/<course folder>/`, then add that folder's exact course name and code to `COURSE_FOLDERS` in `AI_Backend/backend/rag/config.py`. From `AI_Backend`, build the local index:

```powershell
python -m backend.rag.ingest
```

The first index build downloads the multilingual embedding model. Without lecture files, the services and course chatbot can still start; lecture-grounded answers require each teammate to provision approved course material and build the index locally.

## Storage and credentials

Model files, private credentials, uploaded lectures, ChromaDB indexes, caches, and virtual environments are machine-local. Do not add `.env`, `internal_service.key`, student databases, downloaded models, or generated indexes to Git.
