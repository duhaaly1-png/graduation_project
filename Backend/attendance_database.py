import os
import psycopg
from dotenv import load_dotenv

# Load environment variables from Backend/.env
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

def get_attendance_connection():
    return psycopg.connect(
        host=os.getenv("ATTENDANCE_DB_HOST", "localhost"),
        port=os.getenv("ATTENDANCE_DB_PORT", "5432"),
        dbname=os.getenv("ATTENDANCE_DB_NAME", "unimate_attendance"),
        user=os.getenv("ATTENDANCE_DB_USER", "postgres"),
        password=os.getenv("ATTENDANCE_DB_PASSWORD")
    )