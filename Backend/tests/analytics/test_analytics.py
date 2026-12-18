"""
Consolidated regression tests for UniMate Academic Analytics.

Run with:
    python test_analytics.py

All database operations are read-only.
Synthetic records remain in memory.
"""

from copy import deepcopy
from decimal import Decimal
from collections import Counter
import json

from sqlalchemy import text

from database import engine

from academic_analytics.analytics import (
    SISAcademicAnalytics,
    AnalyticsDataError,
)


analytics = SISAcademicAnalytics()

passed = 0


def check(name, condition):

    global passed

    assert condition, f"FAILED: {name}"

    passed += 1

    print("PASS |", name)


def expect_error(name, function, error_type):

    rejected = False

    try:
        function()

    except error_type:
        rejected = True

    check(name, rejected)


def make_record(
    enrollment_id=1,
    course_id="TEST-C1",
    credits=3,
    source_total=None,
    calculated_total=None,
    status="Enrolled",
    semester="1",
    academic_year="2026/2027",
    **assessments,
):

    return {
        "enrollment_id": enrollment_id,
        "course_id": course_id,
        "course_name": course_id,
        "credit_hours": credits,
        "academic_year": academic_year,
        "semester": semester,
        "status": status,

        "source_total_score": source_total,
        "total_score": calculated_total,

        "quizzes": assessments.get("quizzes"),
        "assignments": assessments.get("assignments"),
        "midterm": assessments.get("midterm"),
        "final_exam": assessments.get("final_exam"),
    }


with engine.connect() as connection:

    with connection.begin():

        connection.execute(text(
            "SET TRANSACTION ISOLATION LEVEL "
            "REPEATABLE READ, READ ONLY"
        ))

        scale = analytics.get_grading_scale(
            connection
        )

        threshold = analytics.get_passing_threshold(
            scale
        )

        print()
        print("=== 1. GRADING SCALE TESTS ===")

        check(
            "Eleven university grade classifications",
            len(scale) == 11,
        )

        check(
            "Passing threshold retrieved from database",
            threshold == Decimal("50"),
        )

        boundaries = [
            ("0", "F"),
            ("49.99", "F"),
            ("50", "D"),
            ("52.99", "D"),
            ("53", "D+"),
            ("56", "C-"),
            ("60", "C"),
            ("65", "C+"),
            ("70", "B-"),
            ("75", "B"),
            ("80", "B+"),
            ("85", "A-"),
            ("89.99", "A-"),
            ("90", "A"),
            ("100", "A"),
        ]

        for score, expected in boundaries:

            grade = analytics.classify_score(
                Decimal(score),
                scale,
            )

            check(
                f"Grade boundary {score} = {expected}",
                grade["letter_grade"] == expected,
            )

        invalid_scale = deepcopy(scale)

        invalid_scale[0]["min_percentage"] = Decimal("1")

        expect_error(
            "Incomplete grading scale rejected",
            lambda: analytics.validate_grading_scale(
                invalid_scale
            ),
            AnalyticsDataError,
        )

        overlapping_scale = deepcopy(scale)

        overlapping_scale[0]["max_percentage"] += 1

        expect_error(
            "Overlapping grading ranges rejected",
            lambda: analytics.validate_grading_scale(
                overlapping_scale
            ),
            AnalyticsDataError,
        )

        print()
        print("=== 2. SCORE VALIDATION TESTS ===")

        invalid_values = [
            -1,
            101,
            "invalid",
            float("nan"),
            float("inf"),
            True,
        ]

        for value in invalid_values:

            check(
                f"Invalid score rejected: {value}",
                analytics.valid_score(value) is None,
            )

        check(
            "Missing score remains unavailable",
            analytics.valid_score(None) is None,
        )

        check(
            "Zero remains a valid recorded score",
            analytics.valid_score(0) == Decimal("0"),
        )

        imported = analytics.prepare_records(
            [
                make_record(
                    source_total=90,
                    calculated_total=70,
                )
            ],
            scale,
        )[0]

        check(
            "Source total takes priority",
            imported["recorded_score"] == 90
            and imported["score_source"]
                == "imported_source_total",
        )

        calculated = analytics.prepare_records(
            [
                make_record(
                    calculated_total=88,
                )
            ],
            scale,
        )[0]

        check(
            "Calculated total used when source is absent",
            calculated["recorded_score"] == 88
            and calculated["score_source"]
                == "calculated_total",
        )

        missing = analytics.prepare_records(
            [make_record()],
            scale,
        )[0]

        check(
            "Missing scores do not receive a letter grade",
            missing["recorded_score"] is None
            and missing["estimated_letter_grade"] is None
            and missing["score_status"] == "missing",
        )

        invalid = analytics.prepare_records(
            [
                make_record(
                    source_total=120,
                    calculated_total=85,
                )
            ],
            scale,
        )[0]

        check(
            "Invalid source total not silently substituted",
            invalid["score_status"] == "invalid"
            and invalid["recorded_score"] is None,
        )

        expect_error(
            "Duplicate enrollment IDs rejected",
            lambda: analytics.prepare_records(
                [make_record(), make_record()],
                scale,
            ),
            AnalyticsDataError,
        )

        expect_error(
            "Non-positive credits rejected",
            lambda: analytics.prepare_records(
                [make_record(credits=0)],
                scale,
            ),
            AnalyticsDataError,
        )

        print()
        print("=== 3. CONTROLLED GPA AND SUMMARY TESTS ===")

        prepared = analytics.prepare_records(
            [
                make_record(
                    enrollment_id=1,
                    course_id="A",
                    credits=3,
                    source_total=90,
                ),
                make_record(
                    enrollment_id=2,
                    course_id="B",
                    credits=2,
                    source_total=60,
                ),
                make_record(
                    enrollment_id=3,
                    course_id="C",
                    credits=3,
                ),
            ],
            scale,
        )

        summary = analytics.summarize_records(
            prepared,
            threshold,
        )

        check(
            "GPA is correctly weighted by credits",
            summary["provisional_gpa"] == 3.2,
        )

        check(
            "Average score calculated correctly",
            summary["average_score"] == 75.0,
        )

        check(
            "Missing credits excluded from GPA denominator",
            summary["scored_credits"] == 5,
        )

        check(
            "Total enrollment credits preserved",
            summary["total_credits"] == 8,
        )

        check(
            "Score coverage accurately calculated",
            summary["score_coverage_pct"] == 66.67,
        )

        check(
            "Missing score count accurate",
            summary["missing_score_count"] == 1,
        )

        empty = analytics.summarize_records(
            [],
            threshold,
        )

        check(
            "Empty records do not fabricate GPA",
            empty["provisional_gpa"] is None,
        )

        check(
            "Empty records do not fabricate averages",
            empty["average_score"] is None,
        )

        check(
            "Empty records do not fabricate passing rate",
            empty["threshold_alignment_pct"] is None,
        )

        check(
            "Official GPA and standing remain unavailable",
            summary["official_gpa"] is None
            and summary["academic_standing"] is None,
        )

        print()
        print("=== 4. GRADE DISTRIBUTION AND INSIGHTS ===")

        prepared = analytics.prepare_records(
            [
                make_record(
                    enrollment_id=1,
                    course_id="A",
                    source_total=90,
                ),
                make_record(
                    enrollment_id=2,
                    course_id="B",
                    source_total=80,
                ),
                make_record(
                    enrollment_id=3,
                    course_id="C",
                    source_total=49,
                ),
                make_record(
                    enrollment_id=4,
                    course_id="D",
                ),
            ],
            scale,
        )

        distribution = analytics.build_grade_distribution(
            prepared,
            scale,
        )

        counts = {
            row["letter_grade"]: row["count"]
            for row in distribution
        }

        check(
            "Grade distribution counts only valid scores",
            sum(counts.values()) == 3,
        )

        check(
            "Grade distribution classifications accurate",
            counts["A"] == 1
            and counts["B+"] == 1
            and counts["F"] == 1,
        )

        summary = analytics.summarize_records(
            prepared,
            threshold,
        )

        check(
            "Below-threshold recorded score counted",
            summary["below_passing_threshold"] == 1,
        )

        check(
            "Threshold comparison percentage correct",
            summary["threshold_alignment_pct"] == 66.67,
        )

        performance = analytics.build_course_performance(
            prepared
        )

        check(
            "Course performance sorted by score",
            performance[0]["course_id"] == "A",
        )

        check(
            "Unscored course appears after scored courses",
            performance[-1]["course_id"] == "D",
        )

        insights = analytics.build_insights(
            summary,
            performance,
            threshold,
        )

        insight_types = Counter(
            item["type"] for item in insights
        )

        check(
            "Higher performance insights generated",
            insight_types["strength"] == 2,
        )

        check(
            "Below-threshold course receives guidance",
            insight_types["attention"] == 1,
        )

        check(
            "Missing data produces an explicit warning",
            insight_types["information"] == 1,
        )

        print()
        print("=== 5. ASSESSMENTS AND COURSE ATTEMPTS ===")

        prepared = analytics.prepare_records(
            [
                make_record(
                    enrollment_id=1,
                    course_id="TEST-C1",
                    calculated_total=80,
                    quizzes=8,
                    assignments=9,
                    midterm=25,
                    final_exam=38,
                    semester="1",
                ),
                make_record(
                    enrollment_id=2,
                    course_id="TEST-C1",
                    calculated_total=90,
                    quizzes=10,
                    assignments=10,
                    midterm=28,
                    final_exam=42,
                    semester="2",
                ),
            ],
            scale,
        )

        assessment = analytics.build_assessment_summary(
            prepared
        )

        check(
            "Quiz average calculated from available data",
            assessment["quizzes"]["average_raw_score"] == 9,
        )

        check(
            "Assignment scores not treated as completion rate",
            assessment["assignments"]["average_raw_score"] == 9.5
            and assessment["assignments"]["average_percentage"]
                is None,
        )

        check(
            "Assessment maximum not fabricated",
            assessment["midterm"]["maximum_possible_score"]
                is None,
        )

        performance = analytics.build_course_performance(
            prepared
        )

        check(
            "Repeated course attempts grouped correctly",
            len(performance) == 1
            and performance[0]["attempt_count"] == 2,
        )

        check(
            "Repeated course average and best score accurate",
            performance[0]["average_score"] == 85
            and performance[0]["best_score"] == 90,
        )

        semesters = analytics.build_semester_summaries(
            prepared,
            threshold,
        )

        check(
            "Separate semester summaries generated",
            len(semesters) == 2,
        )

        quality = analytics.build_data_quality(
            prepared,
            semesters,
        )

        check(
            "Multiple scored terms detected",
            quality["historical_trend_available"] is True,
        )

        print()
        print("=== 6. ACTUAL STUDENT ANALYTICS ===")

        student_id = "FCDS20260001"

        result = analytics.analyze_student(
            connection,
            student_id,
        )

        summary = result["summary"]

        check(
            "Actual provisional GPA is 2.79",
            summary["provisional_gpa"] == 2.79,
        )

        check(
            "Actual average is 72.83 percent",
            summary["average_score"] == 72.83,
        )

        check(
            "Actual six courses and sixteen credits",
            summary["unique_courses"] == 6
            and summary["total_credits"] == 16,
        )

        check(
            "Actual recorded score coverage is complete",
            summary["score_coverage_pct"] == 100,
        )

        check(
            "Actual six scores meet passing threshold",
            summary["above_passing_threshold"] == 6
            and summary["below_passing_threshold"] == 0,
        )

        check(
            "Historical progression not fabricated",
            result["data_quality"][
                "historical_trend_available"
            ] is False,
        )

        check(
            "Attendance and LMS activity not fabricated",
            result["data_quality"]["attendance_available"] is False
            and result["data_quality"]["lms_activity_available"]
                is False,
        )

        check(
            "Unsupported risk score remains unavailable",
            result["academic_support"]["risk_score"] is None,
        )

        check(
            "All recorded grades marked unofficial",
            all(
                row["is_official"] is False
                for row in result["academic_records"]
            ),
        )

        json.dumps(result, allow_nan=False)

        check(
            "Analytics response is JSON serializable",
            True,
        )

        older = analytics.analyze_student(
            connection,
            "2305002",
        )

        check(
            "Calculated assessment total correctly supported",
            older["data_quality"]["calculated_score_count"] == 1
            and older["summary"]["average_score"] == 88,
        )

        check(
            "Older student provisional GPA calculated correctly",
            older["summary"]["provisional_gpa"] == 3.67,
        )

        check(
            "Actual component scores available",
            all(
                item["available"]
                for item in older["assessment_summary"].values()
            ),
        )

        expect_error(
            "Unknown student rejected",
            lambda: analytics.analyze_student(
                connection,
                "NONEXISTENT-STUDENT",
            ),
            LookupError,
        )

        print()
        print("=== 7. CROSS-DEPARTMENT REGRESSION ===")

        students = [
            "FCDS20260001",
            "FCDS20250001",
            "FCDS20240001",
            "FCDS20230001",

            "FCDS20260371",
            "FCDS20250349",
            "FCDS20240331",
            "FCDS20230313",

            "FCDS20261051",
            "FCDS20250989",
            "FCDS20240936",
            "FCDS20230888",

            "FCDS20260721",
            "FCDS20250679",
            "FCDS20240643",
            "FCDS20230611",
        ]

        for student_id in students:

            result = analytics.analyze_student(
                connection,
                student_id,
            )

            summary = result["summary"]

            # Independently reproduce the existing
            # dashboard provisional GPA SQL calculation.

            dashboard_gpa = connection.execute(
                text("""
                    SELECT ROUND(
                        SUM(
                            gs.grade_points * c.credit_hours
                        ) / NULLIF(
                            SUM(c.credit_hours), 0
                        ),
                        2
                    )

                    FROM public.enrollments e

                    JOIN public.courses c
                        ON c.course_id = e.course_id

                    JOIN public.grades g
                        ON g.enrollment_id = e.enrollment_id

                    JOIN public.grading_scale gs
                        ON COALESCE(
                            g.source_total_score,
                            g.total_score
                        ) >= gs.min_percentage

                        AND (
                            COALESCE(
                                g.source_total_score,
                                g.total_score
                            ) < gs.max_percentage

                            OR (
                                gs.max_percentage = 100

                                AND COALESCE(
                                    g.source_total_score,
                                    g.total_score
                                ) = 100
                            )
                        )

                    WHERE e.student_id = :student_id
                      AND e.status = 'Enrolled'
                """),
                {"student_id": student_id},
            ).scalar_one()

            expected_gpa = (
                float(dashboard_gpa)
                if dashboard_gpa is not None
                else None
            )

            check(
                f"{student_id}: analytics GPA matches dashboard",
                summary["provisional_gpa"] == expected_gpa,
            )

            check(
                f"{student_id}: analytics data integrity",
                result["success"] is True
                and result["read_only"] is True
                and summary["official_gpa"] is None
                and summary["scored_courses"]
                    <= summary["total_records"]
                and sum(
                    row["count"]
                    for row in result["grade_distribution"]
                ) == summary["scored_courses"]
                and result["academic_support"]["risk_score"]
                    is None,
            )

        print()
        print("=== 8. DATABASE-WIDE COMPATIBILITY ===")

        all_students = connection.execute(
            text("""
                SELECT student_id
                FROM public.students
                ORDER BY student_id
            """)
        ).scalars().all()

        validated_students = 0
        scored_students = 0
        unscored_students = 0

        department_counts = Counter()

        for student_id in all_students:

            result = analytics.analyze_student(
                connection,
                student_id,
            )

            summary = result["summary"]

            assert result["success"] is True

            assert result["read_only"] is True

            assert summary["official_gpa"] is None

            assert result["academic_support"]["risk_score"] is None

            assert summary["scored_courses"] <= summary["total_records"]

            gpa = summary["provisional_gpa"]

            if gpa is None:

                unscored_students += 1

            else:

                assert 0 <= gpa <= 4

                scored_students += 1

            json.dumps(
                result,
                allow_nan=False,
            )

            department_counts[
                result["student"]["department"]
            ] += 1

            validated_students += 1

            if validated_students % 500 == 0:

                print(
                    "Validated students:",
                    validated_students,
                    "/",
                    len(all_students),
                )

        check(
            "Every student processed successfully",
            validated_students == len(all_students),
        )

        check(
            "Student score availability totals consistent",
            scored_students + unscored_students
                == validated_students,
        )

        print("Total students:", validated_students)
        print("Students with provisional GPA:", scored_students)
        print("Students without provisional GPA:", unscored_students)

        print()
        print("Department coverage:")

        for department, count in department_counts.items():

            print(department, ":", count)

        print()
        print("=== 9. READ-ONLY PROTECTION ===")

        transaction_mode = connection.execute(
            text("SHOW transaction_read_only")
        ).scalar_one()

        check(
            "Analytics database transaction is read-only",
            transaction_mode == "on",
        )


print()
print("=" * 65)

print("FINAL ACADEMIC ANALYTICS TEST SUMMARY")

print("=" * 65)

print("Total successful checks:", passed)

print("Students independently processed:", validated_students)

print("Failed checks: 0")

print()

print("ALL ACADEMIC ANALYTICS TESTS PASSED")