
import argparse
import sqlite3
from pathlib import Path

from sqlalchemy import text
from database import engine


SOURCE_DB = (
    Path.home()
    / "UniMate_timetable_reference"
    / "timetable_source.db"
)

DEPARTMENT_MAPPING = {
    "8": "Cyber Security",
    "9": "Intelligent Systems",
    "10": "Data Science and AI",
    "11": "Software Industry and Multimedia",
}

TABLES = [
    (
        "students",
        "student_profiles",
        [
            "student_id",
            "department_id",
            "year_level",
            "home_group_number",
            "home_lab_subgroup",
        ],
        5000,
    ),
    (
        "courses",
        "course_metadata",
        [
            "course_id",
            "department_id",
            "year_level",
            "has_lab",
        ],
        158,
    ),
    (
        "program_courses",
        "program_courses",
        [
            "department_id",
            "year_level",
            "course_id",
            "course_type",
            "is_required",
            "is_shared",
            "stream",
            "course_block_id",
        ],
        234,
    ),
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_source():
    require(
        SOURCE_DB.is_file(),
        f"Source database not found: {SOURCE_DB}",
    )

    source = sqlite3.connect(
        SOURCE_DB.resolve().as_uri() + "?mode=ro",
        uri=True,
    )

    source.row_factory = sqlite3.Row
    data = {}

    try:
        source.execute("BEGIN")

        for source_table, target_table, columns, expected in TABLES:
            column_sql = ", ".join(columns)

            rows = source.execute(
                f"SELECT {column_sql} FROM {source_table}"
            ).fetchall()

            data[target_table] = [dict(row) for row in rows]

            require(
                len(rows) == expected,
                f"{source_table}: expected {expected}, "
                f"found {len(rows)}",
            )

            print(
                f"Source {source_table}: "
                f"{len(rows)} records"
            )

    finally:
        source.close()

    return data


def validate_source(data):
    students = data["student_profiles"]
    courses = data["course_metadata"]
    programs = data["program_courses"]

    student_ids = {row["student_id"] for row in students}
    course_ids = {row["course_id"] for row in courses}

    require(
        len(student_ids) == len(students),
        "Duplicate source student IDs",
    )

    require(
        len(course_ids) == len(courses),
        "Duplicate source course IDs",
    )

    for row in students:
        require(
            row["department_id"] in DEPARTMENT_MAPPING
            and row["year_level"] in (1, 2, 3, 4)
            and row["home_group_number"] in (1, 2, 3)
            and row["home_lab_subgroup"] in ("A", "B"),
            "Invalid student scheduling metadata",
        )

    course_map = {
        row["course_id"]: row for row in courses
    }

    for row in courses:
        require(
            row["department_id"] in DEPARTMENT_MAPPING
            and row["year_level"] in (1, 2, 3, 4)
            and row["has_lab"] in (0, 1),
            "Invalid course scheduling metadata",
        )

    program_keys = set()

    for row in programs:
        key = (
            row["department_id"],
            row["year_level"],
            row["course_id"],
        )

        require(
            key not in program_keys,
            f"Duplicate program mapping: {key}",
        )

        program_keys.add(key)

        require(
            row["course_id"] in course_ids,
            f"Missing program course: {row['course_id']}",
        )

        require(
            row["department_id"] in DEPARTMENT_MAPPING
            and row["year_level"] in (1, 2, 3, 4)
            and row["course_type"] in ("Core", "Elective")
            and row["is_required"] in (0, 1)
            and row["is_shared"] in (0, 1)
            and bool(
                str(row["course_block_id"] or "").strip()
            ),
            f"Invalid program metadata: {key}",
        )

        expected_stream = (
            "SIM"
            if row["department_id"] == "11"
            else "FCDS_MAIN"
        )

        require(
            row["stream"] == expected_stream,
            f"Invalid program stream: {key}",
        )

        course = course_map[row["course_id"]]

        require(
            (course["department_id"] == "11")
            == (row["department_id"] == "11"),
            f"SIM isolation violation: {key}",
        )

        require(
            row["year_level"] == course["year_level"],
            f"Program course year mismatch: {key}",
        )

    print("Source metadata validation: PASSED")


def normalize(value):
    return " ".join(
        str(value).strip().lower().split()
    )


def validate_postgres(conn, data):
    pg_students = {
        row["student_id"]: dict(row)
        for row in conn.execute(text("""
            SELECT student_id,
                   department,
                   academic_year
            FROM public.students
        """)).mappings()
    }

    pg_courses = {
        row["course_id"]: dict(row)
        for row in conn.execute(text("""
            SELECT course_id, academic_year
            FROM public.courses
        """)).mappings()
    }

    student_errors = []

    for row in data["student_profiles"]:
        student_id = row["student_id"]
        target = pg_students.get(student_id)

        if target is None:
            student_errors.append(
                (student_id, "Missing student")
            )
            continue

        expected_department = DEPARTMENT_MAPPING[
            row["department_id"]
        ]

        if normalize(target["department"]) != normalize(
            expected_department
        ):
            student_errors.append(
                (student_id, "Department mismatch")
            )

        if target["academic_year"] != row["year_level"]:
            student_errors.append(
                (student_id, "Academic year mismatch")
            )

    course_errors = []

    for row in data["course_metadata"]:
        course_id = row["course_id"]
        target = pg_courses.get(course_id)

        if target is None:
            course_errors.append(
                (course_id, "Missing course")
            )
            continue

        if target["academic_year"] != row["year_level"]:
            course_errors.append(
                (course_id, "Academic year mismatch")
            )

    print(
        f"Student compatibility errors: "
        f"{len(student_errors)}"
    )

    print(
        f"Course compatibility errors: "
        f"{len(course_errors)}"
    )

    for error in student_errors[:10]:
        print("Student:", error)

    for error in course_errors[:10]:
        print("Course:", error)

    require(
        not student_errors and not course_errors,
        "PostgreSQL compatibility validation failed",
    )

    print("PostgreSQL compatibility: PASSED")

    for _, target_table, columns, _ in TABLES:
        actual_columns = set(
            conn.execute(
                text("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'smart_timetable'
                      AND table_name = :table_name
                """),
                {"table_name": target_table},
            ).scalars()
        )

        require(
            actual_columns == set(columns),
            f"Unexpected columns in {target_table}",
        )

        count = conn.execute(text(
            f"SELECT COUNT(*) "
            f"FROM smart_timetable.{target_table}"
        )).scalar_one()

        require(
            count == 0,
            f"{target_table} is not empty",
        )

        print(f"Target {target_table}: empty")


def migrate(conn, data):
    for _, target_table, columns, expected in TABLES:
        column_sql = ", ".join(columns)

        placeholders = ", ".join(
            f":{column}" for column in columns
        )

        statement = text(f"""
            INSERT INTO smart_timetable.{target_table}
            ({column_sql})
            VALUES ({placeholders})
        """)

        rows = data[target_table]

        for start in range(0, len(rows), 1000):
            conn.execute(
                statement,
                rows[start:start + 1000],
            )

        count = conn.execute(text(
            f"SELECT COUNT(*) "
            f"FROM smart_timetable.{target_table}"
        )).scalar_one()

        require(
            count == expected,
            f"Migration count mismatch: {target_table}",
        )

        print(f"Inserted {target_table}: {count}")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply metadata migration",
    )

    args = parser.parse_args()

    print("\n=== SMART TIMETABLE METADATA MIGRATION ===")

    print(
        "Mode:",
        "APPLY" if args.apply else "VALIDATION ONLY",
    )

    print("Source:", SOURCE_DB)

    data = load_source()
    validate_source(data)

    with engine.begin() as conn:
        if args.apply:
            conn.execute(text("""
                LOCK TABLE
                    public.students,
                    public.courses
                IN SHARE MODE
            """))

            conn.execute(text("""
                LOCK TABLE
                    smart_timetable.student_profiles,
                    smart_timetable.course_metadata,
                    smart_timetable.program_courses
                IN ACCESS EXCLUSIVE MODE
            """))
        else:
            conn.execute(text("""
                SET TRANSACTION
                ISOLATION LEVEL REPEATABLE READ,
                READ ONLY
            """))

        validate_postgres(conn, data)

        if args.apply:
            migrate(conn, data)

    if args.apply:
        print("\nMIGRATION COMMITTED SUCCESSFULLY")
    else:
        print("\nVALIDATION COMPLETED SUCCESSFULLY")
        print("No records were inserted or modified.")

    print("Total metadata records:", sum(
        len(rows) for rows in data.values()
    ))


if __name__ == "__main__":
    main()
