"""UniMate: pseudonymized SQLite -> PostgreSQL staging import.

Run from Backend/ after copying this file there:
    python migrate_sqlite.py                  # read-only dry run
    python migrate_sqlite.py --write-staging  # replace staging rows only

The source database must be stored locally as Backend/sis_database.db.
This script does NOT write to public tables or persist an identity lookup.
Pseudonyms are assigned deterministically within each run, but not meant for
reidentification or for joining to the original dataset later.
"""
import argparse
import sqlite3
from pathlib import Path

from sqlalchemy import text
from database import engine

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "sis_database.db"
DEPARTMENTS = {
    "8": "Cyber Security",
    "9": "Intelligent Systems",
    "10": "Data Science and AI",
    "11": "Software Industry and Multimedia",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-staging", action="store_true", help="Explicitly load staging tables")
    args = parser.parse_args()
    if not SOURCE.is_file():
        raise SystemExit(f"Source SQLite file missing: {SOURCE}")

    # Open SQLite read-only, never update the source.
    src = sqlite3.connect(SOURCE.as_uri() + "?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    try:
        students = src.execute("SELECT student_id, department_id, year_level, cohort_year FROM students ORDER BY student_id").fetchall()
        courses = src.execute("SELECT course_id, course_name, department_id, credits, year_level FROM courses ORDER BY course_id").fetchall()
        enrollments = src.execute("SELECT enrollment_id, student_id, course_id, semester, enrollment_status FROM enrollments ORDER BY enrollment_id").fetchall()
        grades = src.execute("SELECT student_id, course_id, semester, numeric_grade, letter_grade, grade_points FROM grades").fetchall()
    finally:
        src.close()

    student_ids = {r["student_id"]: r["student_id"] for r in students}
    course_ids = {r["course_id"] for r in courses}
    enrollment_keys = {}
    for i, r in enumerate(enrollments, 1):
        key = (r["student_id"], r["course_id"], r["semester"])
        if key in enrollment_keys:
            raise ValueError("Duplicate enrollment key; import aborted")
        if r["student_id"] not in student_ids or r["course_id"] not in course_ids:
            raise ValueError("Orphan enrollment; import aborted")
        enrollment_keys[key] = f"E{i:08d}"
    grade_keys = {}
    for r in grades:
        key = (r["student_id"], r["course_id"], r["semester"])
        if key in grade_keys or key not in enrollment_keys:
            raise ValueError("Duplicate or orphan grade; import aborted")
        grade_keys[key] = r
    if len(grade_keys) != len(enrollment_keys):
        raise ValueError("Missing grades; import aborted")
    if len(students) > 999999:
        raise ValueError("Student ID scheme exhausted")

    print("Validation passed (counts only; no identifying records displayed):")
    print(f"  Students: {len(students):,}")
    print(f"  Courses: {len(courses):,}")
    print(f"  Enrollments: {len(enrollments):,}")
    print(f"  Grades: {len(grades):,}")
    print("Original student IDs preserved. Synthetic names only.")
    print("NOTE: 'Enrolled' source status and recorded grades conflict; academic completion is NOT inferred.")
    print("NOTE: Source semester is preserved; academic period is 2026/2027.")
    if not args.write_staging:
        print("DRY RUN ONLY. To load staging, run: python migrate_sqlite.py --write-staging")
        return

    student_rows = [
    dict(
        source_student_id=r["student_id"],
        student_id=r["student_id"],
        full_name=f"Test Student {i:06d}",
        faculty=(
            "Faculty of Science"
            if DEPARTMENTS.get(str(r["department_id"]))
            == "Software Industry and Multimedia"
            else "Faculty of Computing and Data Sciences"
        ),
        department=DEPARTMENTS.get(
            str(r["department_id"]),
            "Unmapped Program"
        ),
        academic_year=r["year_level"],
        enrollment_year=r["cohort_year"]
    )
    for i, r in enumerate(students, 1)
]
    course_rows = [dict(source_course_id=r["course_id"], course_name=r["course_name"],
                        department=DEPARTMENTS.get(str(r["department_id"]), "Unmapped Program"),
                        credit_hours=r["credits"], academic_year=r["year_level"], official_course_code=None)
                   for r in courses]
  

    enrollment_rows = [
        dict(
            source_enrollment_id=enrollment_keys[
                (r["student_id"], r["course_id"], r["semester"])
            ],
            student_id=r["student_id"],
            course_id=r["course_id"],
            semester=str(r["semester"]),
            academic_year="2026/2027",
            status=r["enrollment_status"]
        )
        for r in enrollments
    ]


    grade_rows = [
        dict(
            source_enrollment_id=enrollment_keys[key],
            total_score=r["numeric_grade"],
            letter_grade=r["letter_grade"],
            grade_points=r["grade_points"]
        )
        for key, r in grade_keys.items()
    ] 

    # Atomic staging-only transaction: any failure rolls everything back.
    with engine.begin() as conn:
        existing = conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema='import_staging' AND table_name IN ('students','courses','enrollments','grades')")).scalars().all()
        if set(existing) != {"students", "courses", "enrollments", "grades"}:
            raise RuntimeError("Staging schema incomplete; no changes made")
        # Fail closed rather than delete an earlier staging import.
        for table in ("students", "courses", "enrollments", "grades"):
            n = conn.execute(text(f'SELECT COUNT(*) FROM import_staging.{table}')).scalar_one()
            if n:
                raise RuntimeError(f"import_staging.{table} already has {n} rows; refusing to overwrite")
        statements = [
            ("INSERT INTO import_staging.students (source_student_id,student_id,full_name,faculty,department,academic_year,enrollment_year) VALUES (:source_student_id,:student_id,:full_name,:faculty,:department,:academic_year,:enrollment_year)", student_rows),
            ("INSERT INTO import_staging.courses (source_course_id,course_name,department,credit_hours,academic_year,official_course_code) VALUES (:source_course_id,:course_name,:department,:credit_hours,:academic_year,:official_course_code)", course_rows),
            ("INSERT INTO import_staging.enrollments (source_enrollment_id,student_id,course_id,semester,academic_year,status) VALUES (:source_enrollment_id,:student_id,:course_id,:semester,:academic_year,:status)", enrollment_rows),
            ("INSERT INTO import_staging.grades (source_enrollment_id,total_score,letter_grade,grade_points) VALUES (:source_enrollment_id,:total_score,:letter_grade,:grade_points)", grade_rows),
        ]
        for sql, rows in statements:
            conn.execute(text(sql), rows)
        for table, expected in (("students",len(student_rows)),("courses",len(course_rows)),("enrollments",len(enrollment_rows)),("grades",len(grade_rows))):
            actual = conn.execute(text(f'SELECT COUNT(*) FROM import_staging.{table}')).scalar_one()
            if actual != expected:
                raise RuntimeError(f"Staging count mismatch for {table}: {actual} vs {expected}")
    print("SUCCESS: staging import committed. public tables were not modified.")


if __name__ == "__main__":
    main()