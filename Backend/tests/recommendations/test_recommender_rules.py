
import unittest
from unittest.mock import MagicMock
from recommendations.recommender import SISCourseRecommender


def make_course(
    code,
    year=1,
    prerequisites="None",
    required=True,
    credits=3
):
    return {
        "course_code": code,
        "course_title": f"Test Course {code}",
        "credit_hours": credits,
        "academic_year": year,
        "course_type": "Core" if required else "Elective",
        "is_required": required,
        "prerequisites": prerequisites,
    }


def make_grade(code, score):
    return {
        "course_id": code,
        "total_score": score,
    }


class TestRecommenderRules(unittest.TestCase):

    def setUp(self):
        self.recommender = SISCourseRecommender()

        self.curriculum = [
            make_course("TEST101"),
            make_course("TEST102"),
            make_course(
                "TEST201",
                year=2,
                prerequisites="TEST101"
            ),
            make_course(
                "TEST202",
                year=2,
                prerequisites="TEST101, TEST102"
            ),
            make_course("TEST301", year=3),
        ]

    def recommend(
        self,
        enrolled=None,
        grades=None,
        curriculum=None,
        year=2
    ):
        connection = MagicMock()

        student_result = MagicMock()
        student_result.mappings.return_value.first.return_value = {
            "student_id": "TEST_STUDENT",
            "department": "Data Science and AI",
            "academic_year": year,
        }

        enrollment_result = MagicMock()
        enrollment_result.mappings.return_value.all.return_value = [
            {"course_id": code}
            for code in (enrolled or [])
        ]

        grade_result = MagicMock()
        grade_result.mappings.return_value.all.return_value = (
            grades or []
        )

        threshold_result = MagicMock()
        threshold_result.scalar.return_value = 50

        curriculum_result = MagicMock()
        curriculum_result.mappings.return_value.all.return_value = (
            self.curriculum
            if curriculum is None
            else curriculum
        )

        connection.execute.side_effect = [
            student_result,
            enrollment_result,
            grade_result,
            threshold_result,
            curriculum_result,
        ]

        return self.recommender.recommend(
            connection,
            "TEST_STUDENT",
            top_n=20
        )

    @staticmethod
    def course_ids(result):
        return {
            course["course_id"]
            for course in result["recommendations"]
        }

    # 1. Passed course exclusion
    def test_passed_course_excluded(self):
        result = self.recommend(
            grades=[make_grade("TEST101", 85)]
        )

        self.assertNotIn(
            "TEST101", self.course_ids(result)
        )

    # 2. Failed course retake priority
    def test_failed_course_priority(self):
        baseline = self.recommend()

        result = self.recommend(
            grades=[make_grade("TEST101", 40)]
        )

        original = next(
            c for c in baseline["recommendations"]
            if c["course_id"] == "TEST101"
        )

        retake = next(
            c for c in result["recommendations"]
            if c["course_id"] == "TEST101"
        )

        self.assertEqual(
            retake["score"], original["score"] + 30
        )

        self.assertIn(
            "Retake Priority", retake["tags"]
        )

    # 3. Passing grade boundary
    def test_exactly_50_is_passed(self):
        result = self.recommend(
            grades=[make_grade("TEST101", 50)]
        )

        self.assertNotIn(
            "TEST101", self.course_ids(result)
        )

    # 4. Failing grade boundary
    def test_below_50_is_failed(self):
        result = self.recommend(
            grades=[make_grade("TEST101", 49.99)]
        )

        course = next(
            c for c in result["recommendations"]
            if c["course_id"] == "TEST101"
        )

        self.assertIn(
            "Retake Priority", course["tags"]
        )

    # 5. Satisfied prerequisite
    def test_satisfied_prerequisite(self):
        result = self.recommend(
            grades=[make_grade("TEST101", 80)]
        )

        self.assertIn(
            "TEST201", self.course_ids(result)
        )

    # 6. Failed prerequisite
    def test_failed_prerequisite(self):
        result = self.recommend(
            grades=[make_grade("TEST101", 40)]
        )

        self.assertNotIn(
            "TEST201", self.course_ids(result)
        )

    # 7. Multiple prerequisites satisfied
    def test_multiple_prerequisites_satisfied(self):
        result = self.recommend(
            grades=[
                make_grade("TEST101", 80),
                make_grade("TEST102", 75),
            ]
        )

        self.assertIn(
            "TEST202", self.course_ids(result)
        )

    # 8. Only one prerequisite satisfied
    def test_partial_prerequisites(self):
        result = self.recommend(
            grades=[make_grade("TEST101", 80)]
        )

        self.assertNotIn(
            "TEST202", self.course_ids(result)
        )

    # 9. Previously failed but subsequently passed
    def test_failed_then_passed(self):
        result = self.recommend(
            grades=[
                make_grade("TEST101", 40),
                make_grade("TEST101", 85),
            ]
        )

        self.assertNotIn(
            "TEST101", self.course_ids(result)
        )

        self.assertIn(
            "TEST201", self.course_ids(result)
        )

    # 10. Currently enrolled course
    def test_enrolled_course_excluded(self):
        result = self.recommend(
            enrolled=["TEST101"]
        )

        self.assertNotIn(
            "TEST101", self.course_ids(result)
        )

    # 11. Future-year course
    def test_future_year_excluded(self):
        result = self.recommend(year=2)

        self.assertNotIn(
            "TEST301", self.course_ids(result)
        )

    # 12. No eligible courses
    def test_no_eligible_courses(self):
        result = self.recommend(
            curriculum=[make_course("TEST101")],
            grades=[make_grade("TEST101", 90)]
        )

        self.assertEqual(
            result["eligible_courses"], 0
        )

        self.assertEqual(
            result["recommendations"], []
        )


    # 13. Maximum possible recommendation score
    def test_maximum_rubric_score(self):
        result = self.recommend(
            year=2,
            curriculum=[
                make_course(
                    "TEST201",
                    year=2,
                    prerequisites="TEST101",
                    required=True,
                    credits=3
                )
            ],
            grades=[
                make_grade("TEST101", 85),
                make_grade("TEST201", 40),
            ]
        )

        course = result["recommendations"][0]

        self.assertEqual(course["score"], 125)
        self.assertEqual(course["max_score"], 125.0)
        self.assertEqual(course["match_percentage"], 100)

    # 14. Normal recommendation percentage
    def test_normal_match_percentage(self):
        result = self.recommend(
            year=1,
            curriculum=[make_course("TEST101")]
        )

        course = result["recommendations"][0]

        self.assertEqual(course["score"], 90)
        self.assertEqual(course["max_score"], 125.0)
        self.assertEqual(course["match_percentage"], 72)



if __name__ == "__main__":
    unittest.main(verbosity=2)
