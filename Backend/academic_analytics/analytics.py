"""
UniMate Academic Analytics.

Read-only academic performance analysis adapted from the
team's original SISAcademicAnalytics feature.

Recorded scores and derived GPA estimates are provisional.
This module does not establish official grades, academic
standing, or predictions of academic failure.
"""

from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from sqlalchemy import text


class AnalyticsDataError(ValueError):
    pass


class SISAcademicAnalytics:

    ASSESSMENT_FIELDS = (
        "quizzes",
        "assignments",
        "midterm",
        "final_exam",
    )

    # ======================================================
    # NUMERIC HELPERS
    # ======================================================

    @staticmethod
    def valid_number(value):

        if value is None or isinstance(value, bool):
            return None

        try:
            number = Decimal(str(value))

        except (InvalidOperation, ValueError, TypeError):
            return None

        if not number.is_finite():
            return None

        return number

    @classmethod
    def valid_score(cls, value):

        number = cls.valid_number(value)

        if number is None:
            return None

        if not Decimal("0") <= number <= Decimal("100"):
            return None

        return number

    @staticmethod
    def rounded(value, places=2):

        if value is None:
            return None

        quantum = Decimal("1").scaleb(-places)

        return float(
            value.quantize(
                quantum,
                rounding=ROUND_HALF_UP,
            )
        )

    @staticmethod
    def average(values):

        if not values:
            return None

        return sum(values, Decimal("0")) / len(values)

    # ======================================================
    # STUDENT AND ACADEMIC RECORDS
    # ======================================================

    def get_student(self, connection, student_id):

        student = connection.execute(
            text("""
                SELECT
                    student_id,
                    full_name,
                    faculty,
                    department,
                    academic_year,
                    enrollment_year
                FROM public.students
                WHERE student_id = :student_id
            """),
            {"student_id": student_id},
        ).mappings().first()

        if student is None:
            raise LookupError("Student not found.")

        return dict(student)

    def get_academic_records(self, connection, student_id):

        rows = connection.execute(
            text("""
                SELECT
                    e.enrollment_id,
                    e.course_id,
                    c.course_name,
                    c.credit_hours,
                    e.academic_year,
                    e.semester,
                    e.status,

                    g.grade_id,
                    g.quizzes,
                    g.assignments,
                    g.midterm,
                    g.final_exam,
                    g.total_score,
                    g.source_total_score

                FROM public.enrollments e

                JOIN public.courses c
                    ON c.course_id = e.course_id

                LEFT JOIN public.grades g
                    ON g.enrollment_id = e.enrollment_id

                WHERE e.student_id = :student_id

                ORDER BY
                    e.academic_year,
                    e.semester,
                    e.course_id,
                    e.enrollment_id
            """),
            {"student_id": student_id},
        ).mappings().all()

        return [dict(row) for row in rows]

    # ======================================================
    # UNIVERSITY GRADING SCALE
    # ======================================================

    def get_grading_scale(self, connection):

        rows = connection.execute(
            text("""
                SELECT
                    letter_grade,
                    min_percentage,
                    max_percentage,
                    equivalent_grade,
                    grade_points
                FROM public.grading_scale
                ORDER BY min_percentage ASC
            """)
        ).mappings().all()

        return self.validate_grading_scale(rows)

    def validate_grading_scale(self, rows):

        if not rows:
            raise AnalyticsDataError(
                "University grading scale is unavailable."
            )

        scale = []
        seen_letters = set()

        for row in rows:

            letter = str(
                row["letter_grade"]
            ).strip().upper()

            minimum = self.valid_score(
                row["min_percentage"]
            )

            maximum = self.valid_score(
                row["max_percentage"]
            )

            points = self.valid_number(
                row["grade_points"]
            )

            if (
                not letter
                or letter in seen_letters
                or minimum is None
                or maximum is None
                or points is None
                or minimum >= maximum
                or points < 0
                or points > 4
            ):
                raise AnalyticsDataError(
                    "Invalid university grading scale."
                )

            seen_letters.add(letter)

            scale.append({
                "letter_grade": letter,
                "min_percentage": minimum,
                "max_percentage": maximum,
                "equivalent_grade": row.get(
                    "equivalent_grade"
                ),
                "grade_points": points,
            })

        scale.sort(
            key=lambda row: row["min_percentage"]
        )

        if (
            scale[0]["min_percentage"] != 0
            or scale[-1]["max_percentage"] != 100
        ):
            raise AnalyticsDataError(
                "Grading scale must cover 0 to 100."
            )

        for previous, current in zip(
            scale,
            scale[1:],
        ):

            if (
                previous["max_percentage"]
                != current["min_percentage"]
            ):
                raise AnalyticsDataError(
                    "Grading scale has overlapping "
                    "or missing percentage ranges."
                )

            if (
                current["grade_points"]
                < previous["grade_points"]
            ):
                raise AnalyticsDataError(
                    "Grade points are not ordered correctly."
                )

        return scale

    def classify_score(self, score, scale):

        if score is None:
            return None

        for row in scale:

            minimum = row["min_percentage"]
            maximum = row["max_percentage"]

            if minimum <= score and (
                score < maximum
                or (maximum == 100 and score == 100)
            ):
                return row

        return None

    def get_passing_threshold(self, scale):

        passing_rows = [
            row["min_percentage"]
            for row in scale
            if row["grade_points"] > 0
        ]

        if not passing_rows:
            raise AnalyticsDataError(
                "Passing threshold cannot be determined."
            )

        return min(passing_rows)

    # ======================================================
    # NORMALIZE ACADEMIC RECORDS
    # ======================================================

    def prepare_records(self, records, scale):

        prepared = []
        seen_enrollments = set()

        for record in records:

            enrollment_id = record["enrollment_id"]

            if enrollment_id in seen_enrollments:
                raise AnalyticsDataError(
                    "Duplicate academic enrollment records."
                )

            seen_enrollments.add(enrollment_id)

            credits = self.valid_number(
                record["credit_hours"]
            )

            if (
                credits is None
                or credits <= 0
                or credits != credits.to_integral_value()
            ):
                raise AnalyticsDataError(
                    "Invalid course credit hours."
                )

            # Match the existing academic-summary and
            # academic-history endpoints exactly.
            #
            # Imported source totals take priority when
            # present. Otherwise use calculated totals.

            source_total = record.get(
                "source_total_score"
            )

            calculated_total = record.get(
                "total_score"
            )

            if source_total is not None:

                raw_score = source_total

                score_source = "imported_source_total"

            elif calculated_total is not None:

                raw_score = calculated_total

                score_source = "calculated_total"

            else:

                raw_score = None

                score_source = "unavailable"

            score = self.valid_score(raw_score)

            score_status = (
                "missing"
                if raw_score is None
                else "invalid"
                if score is None
                else "available"
            )

            classification = self.classify_score(
                score,
                scale,
            )

            assessment_scores = {}

            for field in self.ASSESSMENT_FIELDS:

                value = self.valid_number(
                    record.get(field)
                )

                assessment_scores[field] = (
                    value
                    if value is not None and value >= 0
                    else None
                )

            prepared.append({
                "enrollment_id": enrollment_id,
                "course_id": record["course_id"],
                "course_name": record["course_name"],
                "credit_hours": int(credits),
                "academic_year": record["academic_year"],
                "semester": record["semester"],
                "status": record["status"],

                "recorded_score": score,
                "score_source": score_source,
                "score_status": score_status,

                "estimated_letter_grade": (
                    classification["letter_grade"]
                    if classification else None
                ),

                "estimated_grade_points": (
                    classification["grade_points"]
                    if classification else None
                ),

                "assessments": assessment_scores,

                "is_official": False,
            })

        return prepared

    # ======================================================
    # ACADEMIC PERFORMANCE SUMMARY
    # ======================================================

    def summarize_records(
        self,
        records,
        passing_threshold,
    ):

        scored = [
            record
            for record in records
            if record["recorded_score"] is not None
        ]

        weighted_points = Decimal("0")
        scored_credits = 0

        for record in scored:

            points = record["estimated_grade_points"]

            if points is not None:

                credits = record["credit_hours"]

                weighted_points += points * credits

                scored_credits += credits

        provisional_gpa = (
            weighted_points / scored_credits
            if scored_credits else None
        )

        scores = [
            record["recorded_score"]
            for record in scored
        ]

        above_threshold = sum(
            score >= passing_threshold
            for score in scores
        )

        below_threshold = sum(
            score < passing_threshold
            for score in scores
        )

        return {
            "total_records": len(records),

            "unique_courses": len({
                row["course_id"]
                for row in records
            }),

            "total_credits": sum(
                row["credit_hours"]
                for row in records
            ),

            "scored_courses": len(scored),
            "scored_credits": scored_credits,

            "missing_score_count": sum(
                row["score_status"] == "missing"
                for row in records
            ),

            "invalid_score_count": sum(
                row["score_status"] == "invalid"
                for row in records
            ),

            "score_coverage_pct": self.rounded(
                Decimal(len(scored))
                * 100 / len(records)
            ) if records else None,

            "average_score": self.rounded(
                self.average(scores)
            ),

            "highest_score": self.rounded(
                max(scores)
            ) if scores else None,

            "lowest_score": self.rounded(
                min(scores)
            ) if scores else None,

            "provisional_gpa": self.rounded(
                provisional_gpa
            ),

            "above_passing_threshold": above_threshold,
            "below_passing_threshold": below_threshold,

            "threshold_alignment_pct": (
                self.rounded(
                    Decimal(above_threshold)
                    * 100 / len(scored)
                )
                if scored else None
            ),

            "official_gpa": None,
            "official_pass_rate": None,
            "academic_standing": None,
        }

    # ======================================================
    # SEMESTER ANALYTICS
    # ======================================================

    def build_semester_summaries(
        self,
        records,
        passing_threshold,
    ):

        terms = defaultdict(list)

        for record in records:

            key = (
                record["academic_year"],
                record["semester"],
            )

            terms[key].append(record)

        result = []

        for academic_year, semester in sorted(terms):

            summary = self.summarize_records(
                terms[(academic_year, semester)],
                passing_threshold,
            )

            result.append({
                "academic_year": academic_year,
                "semester": semester,
                **summary,
                "is_official": False,
            })

        return result

    # ======================================================
    # GRADE DISTRIBUTION
    # ======================================================

    def build_grade_distribution(self, records, scale):

        counts = Counter(
            record["estimated_letter_grade"]
            for record in records
            if record["estimated_letter_grade"] is not None
        )

        total = sum(counts.values())

        return [
            {
                "letter_grade": row["letter_grade"],

                "count": counts[row["letter_grade"]],

                "percentage": self.rounded(
                    Decimal(counts[row["letter_grade"]])
                    * 100 / total
                ) if total else None,
            }

            for row in reversed(scale)
        ]

    # ======================================================
    # COURSE PERFORMANCE
    # ======================================================

    def build_course_performance(self, records):

        courses = defaultdict(list)

        for record in records:

            courses[record["course_id"]].append(
                record
            )

        result = []

        for course_id, attempts in courses.items():

            scores = [
                row["recorded_score"]
                for row in attempts
                if row["recorded_score"] is not None
            ]

            result.append({
                "course_id": course_id,

                "course_name": attempts[0][
                    "course_name"
                ],

                "credit_hours": attempts[0][
                    "credit_hours"
                ],

                "attempt_count": len(attempts),

                "scored_attempt_count": len(scores),

                "average_score": self.rounded(
                    self.average(scores)
                ),

                "best_score": self.rounded(
                    max(scores)
                ) if scores else None,

                "is_official": False,
            })

        result.sort(
            key=lambda course: (
                course["average_score"] is None,
                -(
                    course["average_score"]
                    if course["average_score"] is not None
                    else 0
                ),
                course["course_id"],
            )
        )

        return result

    # ======================================================
    # ASSESSMENT ANALYSIS
    # ======================================================

    def build_assessment_summary(self, records):

        result = {}

        for field in self.ASSESSMENT_FIELDS:

            values = [
                row["assessments"][field]
                for row in records
                if row["assessments"][field] is not None
            ]

            result[field] = {
                "available": bool(values),

                "record_count": len(values),

                "average_raw_score": self.rounded(
                    self.average(values)
                ),

                "highest_raw_score": self.rounded(
                    max(values)
                ) if values else None,

                "lowest_raw_score": self.rounded(
                    min(values)
                ) if values else None,

                # Assessment maxima have not yet been
                # verified as an official university policy.
                "maximum_possible_score": None,
                "average_percentage": None,
            }

        return result

    # ======================================================
    # EXPLAINABLE ACADEMIC GUIDANCE
    # ======================================================

    def build_insights(
        self,
        summary,
        course_performance,
        passing_threshold,
    ):

        insights = []

        scored_courses = [
            course
            for course in course_performance
            if course["average_score"] is not None
        ]

        if not scored_courses:

            return [{
                "type": "information",
                "title": "Academic scores unavailable",
                "message": (
                    "There are not enough recorded scores "
                    "to provide academic performance insights."
                ),
            }]

        strong_courses = [
            course
            for course in scored_courses
            if course["average_score"] >= 80
        ]

        for course in strong_courses[:3]:

            insights.append({
                "type": "strength",

                "title": "Higher recorded performance",

                "course_id": course["course_id"],

                "message": (
                    f"{course['course_name']} has an "
                    f"average recorded score of "
                    f"{course['average_score']:.1f}%."
                ),
            })

        below_threshold = [
            course
            for course in scored_courses
            if course["average_score"]
            < float(passing_threshold)
        ]

        for course in reversed(below_threshold):

            insights.append({
                "type": "attention",

                "title": "Review this course",

                "course_id": course["course_id"],

                "message": (
                    f"{course['course_name']} has a "
                    f"recorded average below the university's "
                    f"{passing_threshold:g}% passing threshold. "
                    "Review the course material and confirm "
                    "the recorded score with your instructor."
                ),
            })

        if len(scored_courses) >= 2:

            weakest = scored_courses[-1]

            strongest = scored_courses[0]

            if (
                weakest["average_score"]
                < strongest["average_score"]
                and weakest["average_score"]
                >= float(passing_threshold)
            ):

                insights.append({
                    "type": "improvement",

                    "title": "Prioritize revision",

                    "course_id": weakest["course_id"],

                    "message": (
                        f"{weakest['course_name']} has the "
                        "lowest average among your available "
                        "recorded course scores. Consider "
                        "allocating more revision time to it."
                    ),
                })

        if (
            summary["missing_score_count"] > 0
            or summary["invalid_score_count"] > 0
        ):

            insights.append({
                "type": "information",

                "title": "Incomplete academic records",

                "message": (
                    "Some academic scores are missing or "
                    "invalid. The displayed estimates use "
                    "only available valid scores."
                ),
            })

        return insights

    # ======================================================
    # DATA AVAILABILITY AND LIMITATIONS
    # ======================================================

    def build_data_quality(self, records, semesters):

        score_sources = Counter(
            row["score_source"]
            for row in records
            if row["score_status"] == "available"
        )

        available_assessments = sum(
            any(
                value is not None
                for value in row["assessments"].values()
            )
            for row in records
        )

        return {
            "total_records": len(records),

            "imported_score_count": score_sources[
                "imported_source_total"
            ],

            "calculated_score_count": score_sources[
                "calculated_total"
            ],

            "missing_score_count": sum(
                row["score_status"] == "missing"
                for row in records
            ),

            "invalid_score_count": sum(
                row["score_status"] == "invalid"
                for row in records
            ),

            "assessment_record_count":
                available_assessments,

            "available_term_count": len(semesters),

            "historical_trend_available": (
                sum(
                    semester["provisional_gpa"] is not None
                    for semester in semesters
                ) >= 2
            ),

            "enrollment_status_counts": dict(
                Counter(
                    row["status"]
                    for row in records
                )
            ),

            "official_results_verified": False,

            "attendance_available": False,

            "study_hours_available": False,

            "lms_activity_available": False,

            "assignment_completion_available": False,

            "academic_risk_score_available": False,

            "limitations": [
                "Recorded scores are not verified final grades.",

                "Official cumulative GPA and academic "
                "standing are unavailable.",

                "Attendance, study hours and LMS activity "
                "are not available in the current database.",

                "No validated academic failure prediction "
                "is provided.",
            ],
        }

    # ======================================================
    # JSON-SAFE COURSE RECORDS
    # ======================================================

    def serialize_records(self, records):

        result = []

        for record in records:

            item = dict(record)

            item["recorded_score"] = self.rounded(
                record["recorded_score"]
            )

            item["estimated_grade_points"] = self.rounded(
                record["estimated_grade_points"],
                places=3,
            )

            item["assessments"] = {
                field: self.rounded(value)
                for field, value
                in record["assessments"].items()
            }

            result.append(item)

        return result

    # ======================================================
    # MAIN ANALYTICS ENGINE
    # ======================================================

    def analyze_student(self, connection, student_id):

        student = self.get_student(
            connection,
            student_id,
        )

        scale = self.get_grading_scale(connection)

        passing_threshold = self.get_passing_threshold(
            scale
        )

        raw_records = self.get_academic_records(
            connection,
            student_id,
        )

        records = self.prepare_records(
            raw_records,
            scale,
        )

        # Current enrollment summary follows the
        # dashboard's existing academic-summary endpoint.

        current_records = [
            row for row in records
            if row["status"] == "Enrolled"
        ]

        summary = self.summarize_records(
            current_records,
            passing_threshold,
        )

        semesters = self.build_semester_summaries(
            records,
            passing_threshold,
        )

        course_performance = self.build_course_performance(
            current_records
        )

        data_quality = self.build_data_quality(
            records,
            semesters,
        )

        return {
            "success": True,

            "student_id": student_id,

            "student": student,

            "summary": summary,

            "summary_scope": "current_enrollments",

            "passing_threshold": float(
                passing_threshold
            ),

            "semester_summaries": semesters,

            "grade_distribution":
                self.build_grade_distribution(
                    current_records,
                    scale,
                ),

            "course_performance": course_performance,

            "academic_records": self.serialize_records(
                records
            ),

            "assessment_summary":
                self.build_assessment_summary(
                    current_records
                ),

            "insights": self.build_insights(
                summary,
                course_performance,
                passing_threshold,
            ),

            "data_quality": data_quality,

            "academic_support": {
                "risk_score": None,

                "risk_level": None,

                "status": "insufficient_verified_data",

                "message": (
                    "A formal academic risk classification "
                    "is unavailable because verified academic "
                    "history and engagement data are missing."
                ),
            },

            "read_only": True,

            "notice": (
                "This analysis uses recorded academic scores "
                "for informational and planning purposes. "
                "All derived GPA and letter grades are "
                "provisional and are not official results."
            ),
        }