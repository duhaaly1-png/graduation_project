import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parent
AI_ROOT = BACKEND_ROOT.parent / "AI_Backend"

load_dotenv(BACKEND_ROOT / ".env")

AI_SERVICE_URL = os.getenv(
    "AI_SERVICE_URL", "http://127.0.0.1:8002"
).rstrip("/")

AI_SERVICE_KEY_FILE = AI_ROOT / os.getenv(
    "UNIMATE_AI_KEY_FILE", "internal_service.key"
)
