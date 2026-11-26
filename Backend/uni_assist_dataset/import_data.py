# import_data.py
import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

SCRIPT_DIR = Path(__file__).resolve().parent
load_dotenv(SCRIPT_DIR.parent / ".env")

DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "unimate_db")

if not DB_USER or not DB_PASSWORD:
    raise RuntimeError("DB_USER and DB_PASSWORD must be set in Backend/.env")

DATABASE_URL = URL.create(
    "postgresql+psycopg",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=DB_PORT,
    database=DB_NAME,
)
engine = create_engine(DATABASE_URL)

DATA_DIR = SCRIPT_DIR

# List of CSV files to import
csv_files = [
    "students",
    "professors",
    "courses",
    "rooms",
    "time_slots",
    "class_sections",
    "enrollments",
    "grades",
    "student_activity",
    "student_time_preferences",
    "professor_availability"
]

def import_csvs():
    print("Starting data import into unimate_db...")
    for file_name in csv_files:
        file_path = os.path.join(DATA_DIR, f"{file_name}.csv")
        if os.path.exists(file_path):
            df = pd.read_csv(file_path)
            # Write dataframe to PostgreSQL table
            df.to_sql(file_name, engine, if_exists='replace', index=False)
            print(f"Successfully imported {file_name}.csv ({len(df)} rows)")
        else:
            print(f"Warning: {file_path} not found.")
    print("Data import complete!")

if __name__ == "__main__":
    import_csvs()
