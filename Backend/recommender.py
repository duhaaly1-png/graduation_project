
from sqlalchemy import text


class SISCourseRecommender:

    MAX_RUBRIC_SCORE = 125.0

    PROGRAM_MAPPING = {
        "Data Science and AI":
            "Data Science & Artificial Intelligence",
        "Data Science & Artificial Intelligence":
            "Data Science & Artificial Intelligence",
        "Cyber Security":
            "Cyber Security Program",
        "Cyber Security Program":
            "Cyber Security Program",
        "Intelligent Systems":
            "Intelligent Systems",
    }

    @staticmethod
    def parse_prerequisites(value):
        if not value:
            return []

        value = str(value).strip()

        if value.lower() in ("none", "null", ""):
            return []

        return [
            code.strip()
            for code in value.split(",")
            if code.strip()
        ]

    def recommend(self, connection, student_id, top_n=6):

        # 1. Retrieve student information
        student = connection.execute(
            text("""
                SELECT student_id, department, academic_year
                FROM students
                WHERE student_id = :student_id
            """),
            {"student_id": student_id}
        ).mappings().first()

        if student is None:
            raise LookupError("Student not found")

        department = student["department"]
        student_level = int(student["academic_year"])

        program = self.PROGRAM_MAPPING.get(department)

        if program is None:
            raise ValueError("Student curriculum is not mapped")

      
        # 2. Retrieve current enrollments
        # Normalize verified legacy codes to official course codes
        enrolled_rows = connection.execute(
            text("""
                SELECT DISTINCT
                    COALESCE(
                        m.official_course_code,
                        e.course_id
                    ) AS course_id
                FROM enrollments e
                LEFT JOIN course_code_mapping m
                    ON m.old_course_code = e.course_id
                    AND m.mapping_status = 'Verified'
                WHERE e.student_id = :student_id
                  AND e.status = 'Enrolled'
            """),
            {"student_id": student_id}
        ).mappings().all()

        enrolled_courses = {
            row["course_id"] for row in enrolled_rows
        }


        # 3. Retrieve verified completed-course results
        
        # 3. Retrieve verified completed-course results
        # Normalize verified legacy codes to official course codes
        grade_rows = connection.execute(
            text("""
                SELECT
                    COALESCE(
                        m.official_course_code,
                        e.course_id
                    ) AS course_id,
                    g.total_score
                FROM enrollments e
                JOIN grades g
                    ON g.enrollment_id = e.enrollment_id
                LEFT JOIN course_code_mapping m
                    ON m.old_course_code = e.course_id
                    AND m.mapping_status = 'Verified'
                WHERE e.student_id = :student_id
                  AND e.status = 'Completed'
                  AND g.total_score IS NOT NULL
            """),
            {"student_id": student_id}
        ).mappings().all()



        # Read passing threshold from grading scale
        passing_grade = connection.execute(
            text("""
                SELECT MIN(min_percentage)
                FROM grading_scale
                WHERE grade_points > 0
            """)
        ).scalar()

        if passing_grade is None:
            raise ValueError("Grading scale is unavailable")

        passing_grade = float(passing_grade)

        passed_courses = {
            row["course_id"]
            for row in grade_rows
            if float(row["total_score"]) >= passing_grade
        }

        failed_courses = {
            row["course_id"]
            for row in grade_rows
            if float(row["total_score"]) < passing_grade
        } - passed_courses

        # 4. Retrieve official program curriculum
        curriculum = connection.execute(
            text("""
                SELECT DISTINCT
                    pc.course_code,
                    ac.course_title,
                    ac.credit_hours,
                    c.academic_year,
                    pc.course_type,
                    pc.is_required,
                    pc.prerequisites
                FROM anu_program_courses pc
                JOIN anu_courses ac
                    ON ac.course_code = pc.course_code
                JOIN courses c
                    ON c.course_id = pc.course_code
                WHERE pc.program_name = :program
            """),
            {"program": program}
        ).mappings().all()

        if not curriculum:
            raise ValueError("Program curriculum not found")

        recommendations = []
        seen_courses = set()

        # 5. Check eligibility and calculate priority
        for course in curriculum:

            course_id = course["course_code"]
            course_level = int(course["academic_year"])
            credits = float(course["credit_hours"])
            is_required = course["is_required"] is True

            prerequisites = self.parse_prerequisites(
                course["prerequisites"]
            )

            if course_id in seen_courses:
                continue

            if course_id in enrolled_courses:
                continue

            if course_id in passed_courses:
                continue

            if course_level > student_level:
                continue

            if not all(
                code in passed_courses
                for code in prerequisites
            ):
                continue

            seen_courses.add(course_id)

            score = 0
            reasons = []
            tags = []

            # Retake priority
            if course_id in failed_courses:
                score += 30
                reasons.append(
                    "Previously failed course"
                )
                tags.append("Retake Priority")

            # Curriculum alignment
            if is_required:
                score += 45
                reasons.append(
                    "Required course in your program"
                )
                tags.append("Core")
            else:
                score += 30
                reasons.append(
                    "Elective in your program"
                )
                tags.append("Elective")

            # Academic year matching
            if course_level == student_level:
                score += 25
                reasons.append(
                    f"Matches your Year {student_level} curriculum"
                )
            else:
                score += 15
                reasons.append(
                    f"Remaining Year {course_level} course"
                )

            # Prerequisite eligibility
            if prerequisites:
                score += 15
                reasons.append(
                    "All prerequisites satisfied"
                )
            else:
                score += 10
                reasons.append(
                    "No prerequisites required"
                )

            # Course credit weighting
            if credits <= 3:
                score += 10
                reasons.append(
                    f"{credits:g}-credit course"
                )
            else:
                score += 5
                reasons.append(
                    "Higher-credit course"
                )

            recommendations.append({
                "course_id": course_id,
                "course_name": course["course_title"],
                "credit_hours": credits,
                "academic_year": course_level,
                "course_type": course["course_type"],
                "is_required": is_required,
                "score": score,
                "max_score": self.MAX_RUBRIC_SCORE,
                "match_percentage": round(
                    score / self.MAX_RUBRIC_SCORE * 100
                ),
                "prerequisites": prerequisites,
                "reasons": reasons,
                "tags": tags,
            })

        # 6. Sort by recommendation priority
        recommendations.sort(
            key=lambda course: (
                -course["score"],
                course["course_id"]
            )
        )

        # 7. Return structured response for Flutter
        return {
            "student_id": student_id,
            "program": program,
            "academic_year": student_level,
            "eligible_courses": len(recommendations),
            "recommendations": recommendations[:top_n],
            "notice": (
                "Recommendations are advisory and based on "
                "available curriculum and verified academic records. "
                "Course availability and registration eligibility "
                "must be confirmed separately."
            ),
        }
