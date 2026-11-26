
import argparse
import sqlite3
from pathlib import Path

from sqlalchemy import text
from database import engine


SOURCE_DB = Path(__file__).resolve().parent / "timetable_source.db"

SCHEMA = "smart_timetable"

TABLES = [
    "instructors",
    "classrooms",
    "time_slots",
    "course_sections",
    "published_timetables",
    "timetable_sessions",
    "course_registrations",
]

EXPECTED_COUNTS = {
    "instructors": 180,
    "classrooms": 96,
    "time_slots": 20,
    "course_sections": 888,
    "published_timetables": 1,
    "timetable_sessions": 1738,
    "course_registrations": 30000,
}


def migrate(apply=False):
    if not SOURCE_DB.is_file():
        raise FileNotFoundError(
            f"Source database not found: {SOURCE_DB}"
        )

    source = sqlite3.connect(
        SOURCE_DB.as_uri() + "?mode=ro",
        uri=True,
    )
    source.row_factory = sqlite3.Row

    try:
        with engine.begin() as target:
            if not apply:
                target.execute(
                    text("SET TRANSACTION READ ONLY")
                )
            else:
                target.execute(text(
                    "LOCK TABLE " +
                    ", ".join(
                        f"{SCHEMA}.{t}" for t in TABLES
                    ) +
                    " IN ACCESS EXCLUSIVE MODE"
                ))

            print("=" * 60)
            print("UNIMATE SMART TIMETABLE MIGRATION")
            print("Mode:", "IMPORT" if apply else "VALIDATION")
            print("=" * 60)

            datasets = {}

            # 1. Validate table structures and record counts.
            for table in TABLES:
                rows = source.execute(
                    f"SELECT * FROM {table}"
                ).fetchall()

                columns = [
                    row[1]
                    for row in source.execute(
                        f"PRAGMA table_info({table})"
                    )
                ]

                target_columns = target.execute(
                    text("""
                        SELECT column_name
                        FROM information_schema.columns
                        WHERE table_schema = :schema
                          AND table_name = :table
                    """),
                    {
                        "schema": SCHEMA,
                        "table": table,
                    },
                ).scalars().all()

                if set(columns) != set(target_columns):
                    raise ValueError(
                        f"Column mismatch in {table}"
                    )

                if len(rows) != EXPECTED_COUNTS[table]:
                    raise ValueError(
                        f"Unexpected record count in {table}"
                    )

                target_count = target.execute(
                    text(
                        f"SELECT COUNT(*) "
                        f"FROM {SCHEMA}.{table}"
                    )
                ).scalar_one()

                if target_count != 0:
                    raise ValueError(
                        f"Target table {table} is not empty. "
                        "Migration stopped to prevent duplicates."
                    )

                datasets[table] = {
                    "columns": columns,
                    "rows": [dict(row) for row in rows],
                }

                print(
                    f"PASS: {table} - "
                    f"{len(rows):,} records"
                )

            # 2. Validate academic references.
            student_ids = set(
                target.execute(
                    text(
                        "SELECT student_id "
                        "FROM public.students"
                    )
                ).scalars().all()
            )

            course_ids = set(
                target.execute(
                    text(
                        "SELECT course_id "
                        "FROM public.courses"
                    )
                ).scalars().all()
            )

            missing_students = {
                row["student_id"]
                for row in datasets[
                    "course_registrations"
                ]["rows"]
                if row["student_id"] not in student_ids
            }

            missing_courses = {
                row["course_id"]
                for row in datasets[
                    "course_sections"
                ]["rows"]
                if row["course_id"] not in course_ids
            }

            if missing_students:
                raise ValueError(
                    f"Missing students: {sorted(missing_students)}"
                )

            if missing_courses:
                raise ValueError(
                    f"Missing courses: {sorted(missing_courses)}"
                )

            print("PASS: All student references exist")
            print("PASS: All course references exist")

            # 3. Validate scheduling references.
            def validate_reference(
                child_table,
                child_column,
                parent_table,
                parent_column,
                nullable=False,
            ):
                parent_ids = {
                    row[parent_column]
                    for row in datasets[parent_table]["rows"]
                }

                invalid = {
                    row[child_column]
                    for row in datasets[child_table]["rows"]
                    if not (
                        nullable
                        and row[child_column] is None
                    )
                    and row[child_column] not in parent_ids
                }

                if invalid:
                    raise ValueError(
                        f"Invalid references: "
                        f"{child_table}.{child_column}: "
                        f"{invalid}"
                    )

                print(
                    f"PASS: {child_table}.{child_column}"
                )

            validate_reference(
                "course_sections", "instructor_id",
                "instructors", "instructor_id", True
            )

            validate_reference(
                "course_sections", "ta_instructor_id",
                "instructors", "instructor_id", True
            )

            validate_reference(
                "timetable_sessions", "instructor_id",
                "instructors", "instructor_id", True
            )

            validate_reference(
                "timetable_sessions", "section_id",
                "course_sections", "section_id"
            )

            validate_reference(
                "timetable_sessions", "room_id",
                "classrooms", "room_id"
            )

            validate_reference(
                "timetable_sessions", "slot_id",
                "time_slots", "slot_id"
            )

            validate_reference(
                "timetable_sessions", "timetable_id",
                "published_timetables", "timetable_id"
            )

            validate_reference(
                "course_registrations", "section_id",
                "course_sections", "section_id"
            )

            print("\nALL PRE-IMPORT VALIDATIONS PASSED")

            if not apply:
                print("No records imported.")
                print("Validation completed successfully.")
                return

            # 4. Import records in dependency order.
            for table in TABLES:
                columns = datasets[table]["columns"]
                rows = datasets[table]["rows"]

                column_sql = ", ".join(
                    f'"{column}"' for column in columns
                )

                value_sql = ", ".join(
                    f":{column}" for column in columns
                )

                statement = text(
                    f"INSERT INTO {SCHEMA}.{table} "
                    f"({column_sql}) VALUES ({value_sql})"
                )

                batch_size = 1000

                for start in range(
                    0, len(rows), batch_size
                ):
                    target.execute(
                        statement,
                        rows[start:start + batch_size],
                    )

                imported_count = target.execute(
                    text(
                        f"SELECT COUNT(*) "
                        f"FROM {SCHEMA}.{table}"
                    )
                ).scalar_one()

                if imported_count != len(rows):
                    raise ValueError(
                        f"Import count mismatch: {table}"
                    )

                print(
                    f"IMPORTED: {table} - "
                    f"{imported_count:,} records"
                )

        print("\nMIGRATION COMPLETED SUCCESSFULLY")

    finally:
        source.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Import data after successful validation",
    )

    args = parser.parse_args()

    try:
        migrate(apply=args.apply)

    except Exception as error:
        print(f"\nFAILED: {error}")
        print("No migration changes committed.")
        raise SystemExit(1)
