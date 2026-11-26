import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "sis_database.db"

if not DB_PATH.exists():
    raise FileNotFoundError(f"Database not found: {DB_PATH}")

connection = sqlite3.connect(DB_PATH)

tables = ["students", "courses", "enrollments", "grades"]

for table in tables:
    print(f"\n{'=' * 50}")
    print(f"TABLE: {table}")

    columns = connection.execute(
        f'PRAGMA table_info("{table}")'
    ).fetchall()

    for column in columns:
        print(f"{column[1]} ({column[2]})")

    count = connection.execute(
        f'SELECT COUNT(*) FROM "{table}"'
    ).fetchone()[0]

    print(f"Total records: {count}")

connection.close()

print("\n" + "=" * 50)
print("DATA VALIDATION")

conn = sqlite3.connect(DB_PATH)

checks = {
    "Duplicate student IDs": """
        SELECT COUNT(*) - COUNT(DISTINCT student_id)
        FROM students
    """,

    "Enrollments with missing students": """
        SELECT COUNT(*)
        FROM enrollments e
        LEFT JOIN students s ON e.student_id = s.student_id
        WHERE s.student_id IS NULL
    """,

    "Enrollments with missing courses": """
        SELECT COUNT(*)
        FROM enrollments e
        LEFT JOIN courses c ON e.course_id = c.course_id
        WHERE c.course_id IS NULL
    """,

    "Duplicate enrollment keys": """
        SELECT COUNT(*) FROM (
            SELECT student_id, course_id, semester
            FROM enrollments
            GROUP BY student_id, course_id, semester
            HAVING COUNT(*) > 1
        )
    """,

    "Grades without matching enrollments": """
        SELECT COUNT(*)
        FROM grades g
        WHERE NOT EXISTS (
            SELECT 1
            FROM enrollments e
            WHERE e.student_id = g.student_id
              AND e.course_id = g.course_id
              AND e.semester = g.semester
        )
    """
}

for name, query in checks.items():
    result = conn.execute(query).fetchone()[0]
    print(f"{name}: {result}")

conn.close()

conn = sqlite3.connect(DB_PATH)

print("\n" + "=" * 50)
print("FINAL GRADE VALIDATION")

checks = {
    "Duplicate grade keys": """
        SELECT COUNT(*)
        FROM (
            SELECT student_id, course_id, semester
            FROM grades
            GROUP BY student_id, course_id, semester
            HAVING COUNT(*) > 1
        )
    """,

    "Enrollments without grades": """
        SELECT COUNT(*)
        FROM enrollments e
        WHERE NOT EXISTS (
            SELECT 1
            FROM grades g
            WHERE g.student_id = e.student_id
              AND g.course_id = e.course_id
              AND g.semester = e.semester
        )
    """,

    "Grades with invalid numeric scores": """
        SELECT COUNT(*)
        FROM grades
        WHERE numeric_grade < 0
           OR numeric_grade > 100
    """
}

for name, query in checks.items():
    result = conn.execute(query).fetchone()[0]
    print(f"{name}: {result}")

conn.close()