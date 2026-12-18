"""
Read-only academic context provider for UniMate's chatbot.

Uses official PostgreSQL records instead of the original
chatbot's SQLite database.
"""

from sqlalchemy import text


class ChatbotContextProvider:

    @staticmethod
    def get_course_catalog(connection):

        rows = connection.execute(
            text("""
                SELECT
                    course_code,
                    course_title AS course_name
                FROM anu_courses
                ORDER BY course_code
            """)
        ).mappings().all()

        return [
            dict(row)
            for row in rows
        ]

    @staticmethod
    def get_student_profile(connection, student_id):

        row = connection.execute(
            text("""
                SELECT
                    student_id,
                    faculty,
                    department,
                    academic_year,
                    enrollment_year
                FROM students
                WHERE student_id = :student_id
            """),
            {
                "student_id": student_id
            },
        ).mappings().first()

        return dict(row) if row else None

    @staticmethod
    def get_course_record(connection, course_code):

        course_code = str(course_code).strip()

        row = connection.execute(
            text("""
                SELECT
                    course_code,
                    course_title,
                    credit_hours,
                    course_url
                FROM anu_courses
                WHERE course_code = :course_code
            """),
            {
                "course_code": course_code
            },
        ).mappings().first()

        if not row:
            return None

        programs = connection.execute(
            text("""
                SELECT
                    program_name,
                    course_type,
                    is_required,
                    prerequisites
                FROM anu_program_courses
                WHERE course_code = :course_code
                ORDER BY program_name
            """),
            {
                "course_code": course_code
            },
        ).mappings().all()

        program_records = []

        for program in programs:

            prerequisite_text = (
                program["prerequisites"]
            )

            prerequisites = []

            if prerequisite_text:

                codes = [
                    code.strip()
                    for code in
                    prerequisite_text.split(",")
                    if code.strip()
                ]

                for code in codes:

                    if code.casefold() in {
                        "none", "null", "n/a", "na"
                    }:
                        continue

                    prerequisite = connection.execute(
                        text("""
                            SELECT
                                course_code,
                                course_title
                            FROM anu_courses
                            WHERE course_code = :code
                        """),
                        {"code": code},
                    ).mappings().first()

                    prerequisites.append({
                        "course_code": code,
                        "course_title": (
                            prerequisite["course_title"]
                            if prerequisite
                            else None
                        ),
                    })

            program_records.append({
                "program_name": program["program_name"],
                "course_type": program["course_type"],
                "is_required": program["is_required"],
                "prerequisites": prerequisites,
                "prerequisites_raw": prerequisite_text,
            })

        return {
            "course_code": row["course_code"],
            "course_title": row["course_title"],
            "credit_hours": float(row["credit_hours"]),
            "course_url": row["course_url"],
            "programs": program_records,
        }

    @staticmethod
    def get_student_enrollments(connection, student_id):

        rows = connection.execute(
            text("""
                SELECT
                    e.enrollment_id,
                    e.course_id,

                    COALESCE(
                        m.official_course_code,
                        e.course_id
                    ) AS official_course_code,

                    c.course_name,
                    c.credit_hours,
                    e.semester,
                    e.academic_year,
                    e.status,

                    COALESCE(
                        g.source_total_score,
                        g.total_score
                    ) AS score

                FROM enrollments e

                JOIN courses c
                    ON c.course_id = e.course_id

                LEFT JOIN grades g
                    ON g.enrollment_id = e.enrollment_id

                LEFT JOIN course_code_mapping m
                    ON m.old_course_code = e.course_id
                    AND m.mapping_status = 'Verified'

                WHERE e.student_id = :student_id

                ORDER BY
                    e.academic_year,
                    e.semester,
                    e.course_id
            """),
            {
                "student_id": student_id
            },
        ).mappings().all()

        records = []

        for row in rows:

            score = row["score"]

            score = (
                float(score)
                if score is not None
                else None
            )

            if score is not None:
                if not 0 <= score <= 100:
                    score = None

            records.append({
                "enrollment_id": row["enrollment_id"],
                "course_id": row["course_id"],
                "official_course_code": (
                    row["official_course_code"]
                ),
                "course_name": row["course_name"],
                "credit_hours": row["credit_hours"],
                "semester": row["semester"],
                "academic_year": row["academic_year"],
                "status": row["status"],
                "score": score,
                "is_official_final_grade": False,
            })

        return records

    def get_student_context(
        self,
        connection,
        student_id,
    ):

        profile = self.get_student_profile(
            connection,
            student_id,
        )

        if not profile:
            return None

        enrollments = self.get_student_enrollments(
            connection,
            student_id,
        )

        current = [
            item for item in enrollments
            if item["status"] == "Enrolled"
        ]

        return {
            "department": profile["department"],
            "faculty": profile["faculty"],
            "study_year": profile["academic_year"],
            "enrollment_year": profile["enrollment_year"],
            "current_courses": current,
            "academic_records": enrollments,
            "official_cumulative_gpa": None,
            "official_academic_standing": None,
            "verified_learning_style": None,
            "verified_mbti": None,
            "notice": (
                "Scores are available academic records "
                "and must not be presented as confirmed "
                "final grades or official cumulative GPA."
            ),
        }