
import unittest

from sqlalchemy import text
from database import engine
from recommendations.recommender import SISCourseRecommender


class TestRecommenderSQL(unittest.TestCase):

    def setUp(self):
        self.conn = engine.connect()
        self.addCleanup(self.conn.close)

        self.transaction = self.conn.begin()
        self.addCleanup(self.transaction.rollback)

        self.recommender = SISCourseRecommender()

        # Restrict queries to temporary tables.
        self.conn.execute(text("""
            SET LOCAL search_path TO pg_temp
        """))

        statements = [
            """
            CREATE TEMP TABLE students (
                student_id VARCHAR PRIMARY KEY,
                department VARCHAR,
                academic_year INTEGER
            ) ON COMMIT DROP
            """,
            """
            CREATE TEMP TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_id VARCHAR,
                course_id VARCHAR,
                status VARCHAR
            ) ON COMMIT DROP
            """,
            """
            CREATE TEMP TABLE grades (
                enrollment_id INTEGER,
                total_score NUMERIC
            ) ON COMMIT DROP
            """,
            """
            CREATE TEMP TABLE grading_scale (
                min_percentage NUMERIC,
                grade_points NUMERIC
            ) ON COMMIT DROP
            """,
            """
            CREATE TEMP TABLE course_code_mapping (
                old_course_code VARCHAR,
                official_course_code VARCHAR,
                mapping_status VARCHAR
            ) ON COMMIT DROP
            """,
            """
            CREATE TEMP TABLE anu_courses (
                course_code VARCHAR PRIMARY KEY,
                course_title TEXT,
                credit_hours NUMERIC
            ) ON COMMIT DROP
            """,
            """
            CREATE TEMP TABLE courses (
                course_id VARCHAR PRIMARY KEY,
                academic_year INTEGER
            ) ON COMMIT DROP
            """,
            """
            CREATE TEMP TABLE anu_program_courses (
                program_name TEXT,
                course_code VARCHAR,
                course_type TEXT,
                is_required BOOLEAN,
                prerequisites TEXT
            ) ON COMMIT DROP
            """,
        ]

        for statement in statements:
            self.conn.execute(text(statement))

        # Insert isolated student.
        self.conn.execute(text("""
            INSERT INTO pg_temp.students VALUES
            ('TEST_STUDENT', 'Data Science and AI', 2)
        """))

        # Passing threshold.
        self.conn.execute(text("""
            INSERT INTO pg_temp.grading_scale VALUES
            (0, 0),
            (50, 1),
            (90, 4)
        """))

        # Verified and unverified mappings.
        self.conn.execute(text("""
            INSERT INTO pg_temp.course_code_mapping VALUES
            ('OLD101', 'TEST101', 'Verified'),
            ('OLD102', 'TEST102', 'Verified'),
            ('OLD103', 'TEST103', 'Pending')
        """))

        # Official courses.
        self.conn.execute(text("""
            INSERT INTO pg_temp.anu_courses VALUES
            ('TEST101', 'Foundation Course', 3),
            ('TEST102', 'Programming Course', 3),
            ('TEST103', 'Mathematics Course', 3),
            ('TEST201', 'Advanced Course', 3)
        """))

        self.conn.execute(text("""
            INSERT INTO pg_temp.courses VALUES
            ('TEST101', 1),
            ('TEST102', 1),
            ('TEST103', 1),
            ('TEST201', 2)
        """))

        self.conn.execute(text("""
            INSERT INTO pg_temp.anu_program_courses VALUES
            (
                'Data Science & Artificial Intelligence',
                'TEST101', 'Core', TRUE, 'None'
            ),
            (
                'Data Science & Artificial Intelligence',
                'TEST102', 'Core', TRUE, 'None'
            ),
            (
                'Data Science & Artificial Intelligence',
                'TEST103', 'Core', TRUE, 'None'
            ),
            (
                'Data Science & Artificial Intelligence',
                'TEST201', 'Core', TRUE, 'TEST101'
            )
        """))

    def add_enrollment(
        self,
        enrollment_id,
        course_id,
        status,
        score=None
    ):
        self.conn.execute(
            text("""
                INSERT INTO pg_temp.enrollments VALUES
                (:id, 'TEST_STUDENT', :course, :status)
            """),
            {
                "id": enrollment_id,
                "course": course_id,
                "status": status,
            }
        )

        if score is not None:
            self.conn.execute(
                text("""
                    INSERT INTO pg_temp.grades VALUES
                    (:id, :score)
                """),
                {
                    "id": enrollment_id,
                    "score": score,
                }
            )

    def recommend(self):
        result = self.recommender.recommend(
            self.conn,
            "TEST_STUDENT",
            top_n=20
        )

        return {
            course["course_id"]: course
            for course in result["recommendations"]
        }

    # 1. Verified legacy enrollment exclusion
    def test_legacy_enrollment_excluded(self):
        self.assertIn("TEST101", self.recommend())

        self.add_enrollment(
            1, "OLD101", "Enrolled"
        )

        self.assertNotIn("TEST101", self.recommend())

    # 2. Verified legacy passed course exclusion
    def test_legacy_passed_course_excluded(self):
        self.assertIn("TEST101", self.recommend())

        self.add_enrollment(
            1, "OLD101", "Completed", 85
        )

        self.assertNotIn("TEST101", self.recommend())

    # 3. Verified legacy failed course retake
    def test_legacy_failed_course_priority(self):
        original = self.recommend()["TEST102"]["score"]

        self.add_enrollment(
            1, "OLD102", "Completed", 40
        )

        course = self.recommend()["TEST102"]

        self.assertEqual(
            course["score"], original + 30
        )

        self.assertIn(
            "Retake Priority", course["tags"]
        )

    # 4. Legacy course satisfies official prerequisite
    def test_legacy_prerequisite_satisfied(self):
        self.assertNotIn("TEST201", self.recommend())

        self.add_enrollment(
            1, "OLD101", "Completed", 80
        )

        self.assertIn("TEST201", self.recommend())

    # 5. Unverified mappings must be ignored
    def test_unverified_mapping_ignored(self):
        self.add_enrollment(
            1, "OLD103", "Enrolled"
        )

        self.assertIn("TEST103", self.recommend())

    # 6. Official course codes still work
    def test_official_course_excluded(self):
        self.assertIn("TEST102", self.recommend())

        self.add_enrollment(
            1, "TEST102", "Enrolled"
        )

        self.assertNotIn("TEST102", self.recommend())

    # 7. Failed legacy course later passed officially
    def test_legacy_failed_then_passed(self):
        self.add_enrollment(
            1, "OLD101", "Completed", 40
        )

        self.add_enrollment(
            2, "TEST101", "Completed", 85
        )

        result = self.recommend()

        self.assertNotIn("TEST101", result)
        self.assertIn("TEST201", result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
