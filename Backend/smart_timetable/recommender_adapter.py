"""
Course Recommender adapter for UniMate Smart Timetable.

Connects existing academic recommendation logic with
validated timetable scheduling candidates.

All database operations are read-only when executed
through the repository's read_only_connection.
"""

from recommendations.recommender import SISCourseRecommender

from .repository import (
    read_only_connection,
    get_student_profile,
    get_published_timetable,
    get_current_enrolled_courses,
    get_current_registrations,
    compare_course_assignments,
    get_available_sections,
)


MODE_CURRENT = "current_courses"
MODE_RECOMMENDED = "recommended_courses"


class UnsupportedCurriculumError(ValueError):
    """Official recommendation curriculum is unavailable."""


class UnsupportedSemesterError(ValueError):
    """Published semester cannot be mapped safely."""


class CandidateDataError(ValueError):
    """Academic or scheduling candidate data is invalid."""


def resolve_academic_semester(profile, timetable):
    """
    Resolve the academic semester code for the imported
    Fall 2026 timetable dataset.

    Year 1 -> Semester 1
    Year 2 -> Semester 3
    Year 3 -> Semester 5
    Year 4 -> Semester 7

    This mapping is dataset-specific and is not assumed
    to represent every future university timetable.
    """

    year_level = profile["year_level"]

    if year_level not in (1, 2, 3, 4):
        raise CandidateDataError(
            "Invalid student scheduling year level."
        )

    if int(profile["academic_year"]) != year_level:
        raise CandidateDataError(
            "Academic year and scheduling year do not match."
        )

    semester = "".join(
        str(timetable["semester"]).lower().split()
    )

    academic_year = (
        str(timetable["academic_year"])
        .strip()
        .replace("/", "-")
    )

    if (
        semester != "fall2026"
        or academic_year != "2026-2027"
    ):
        raise UnsupportedSemesterError(
            "No verified academic semester mapping "
            "exists for this published timetable."
        )

    return str(2 * year_level - 1)



def prepare_current_courses(
    connection,
    student_id,
    profile,
    timetable
):
    """
    Prepare mandatory academic courses for the
    Optimize Current Courses mode.

    Academic enrollments are the authoritative
    source of course selection.

    No courses are substituted or silently removed.
    """

    semester = resolve_academic_semester(
        profile,
        timetable
    )

    enrolled_courses = get_current_enrolled_courses(
        connection,
        student_id,
        timetable["academic_year"],
        semester
    )

    courses = []
    seen_course_ids = set()

    for row in enrolled_courses:

        course_id = row["course_id"]
        course_name = row["course_name"]
        credit_hours = row["credit_hours"]
        course_year = row["course_year"]

        # Validate academic course identity.
        if not course_id or not course_name:
            raise CandidateDataError(
                f"Missing academic course metadata: "
                f"{course_id}"
            )

        # Reject duplicate normalized course records.
        if course_id in seen_course_ids:
            raise CandidateDataError(
                f"Duplicate academic course: {course_id}"
            )

        # Validate academic credit information.
        if credit_hours is None or credit_hours <= 0:
            raise CandidateDataError(
                f"Invalid credit hours for {course_id}"
            )

        # Validate course academic level.
        if course_year not in (1, 2, 3, 4):
            raise CandidateDataError(
                f"Invalid academic year for {course_id}"
            )

        seen_course_ids.add(course_id)

        courses.append({
            "course_id": course_id,
            "course_name": course_name,
            "credit_hours": credit_hours,
            "academic_year": course_year,
            "is_mandatory": True,
            "source": "current_enrollment",
            "score": None,
            "max_score": None,
            "match_percentage": None,
            "sections": []
        })

    return courses


def attach_available_sections(
    connection,
    student_id,
    timetable_id,
    courses
):

    """
    Attach validated scheduling alternatives to
    prepared academic or recommended courses.

    Preserve all course information, including
    mandatory flags and recommendation scores.

    Courses without available sections are retained
    for explicit completeness validation.
    """

    course_ids = [
        course["course_id"]
        for course in courses
    ]

    if len(course_ids) != len(set(course_ids)):
        raise CandidateDataError(
            "Duplicate courses in candidate pool."
        )

    if not course_ids:
        return []

    available_sections = get_available_sections(
        connection,
        student_id,
        timetable_id,
        course_ids
    )

    sections_by_course = {
        course_id: []
        for course_id in course_ids
    }

    seen_section_ids = set()

    for section in available_sections:

        course_id = section["course_id"]
        section_id = section["section_id"]

        # Reject unexpected candidate courses.
        if course_id not in sections_by_course:
            raise CandidateDataError(
                f"Unexpected candidate course: "
                f"{course_id}"
            )

        # Reject duplicate section candidates.
        if section_id in seen_section_ids:
            raise CandidateDataError(
                f"Duplicate candidate section: "
                f"{section_id}"
            )

        seen_section_ids.add(section_id)

        sections_by_course[course_id].append(
            section
        )

    prepared_courses = []

    for course in courses:

        course_id = course["course_id"]

        sections = sections_by_course[course_id]

        # Academic and scheduling credits must agree.
        for section in sections:

            if (
                section["credit_hours"]
                != course["credit_hours"]
            ):
                raise CandidateDataError(
                    f"Credit mismatch for {course_id}"
                )

        # Preserve the original prepared course.
        prepared_course = dict(course)

        prepared_course["sections"] = sorted(
            sections,
            key=lambda section: (
                section["group_number"],
                section["lab_subgroup"] or "",
                section["section_id"]
            )
        )

        prepared_courses.append(
            prepared_course
        )

    return prepared_courses


def summarize_candidate_pool(courses):
    """
    Summarize scheduling candidate completeness.

    Missing mandatory courses block optimization.
    Missing optional courses are reported separately.

    Readiness does not guarantee solver feasibility.
    """

    mandatory_courses = [
        course for course in courses
        if course["is_mandatory"]
    ]

    schedulable_courses = [
        course for course in courses
        if course["sections"]
    ]

    missing_mandatory_courses = sorted(
        course["course_id"]
        for course in mandatory_courses
        if not course["sections"]
    )

    unavailable_optional_courses = sorted(
        course["course_id"]
        for course in courses
        if not course["is_mandatory"]
        and not course["sections"]
    )

    all_sections = [
        section
        for course in courses
        for section in course["sections"]
    ]

    current_section_count = sum(
        1 for section in all_sections
        if section["is_current_section"]
    )

    candidate_session_count = sum(
        len(section["sessions"])
        for section in all_sections
    )

    blocking_reasons = []

    if not courses:
        blocking_reasons.append(
            "NO_COURSES"
        )

    elif not schedulable_courses:
        blocking_reasons.append(
            "NO_AVAILABLE_SECTIONS"
        )

    if missing_mandatory_courses:
        blocking_reasons.append(
            "MISSING_MANDATORY_COURSES"
        )

    return {
        "course_count": len(courses),

        "mandatory_course_count": len(
            mandatory_courses
        ),

        "schedulable_course_count": len(
            schedulable_courses
        ),

        "total_course_credits": sum(
            course["credit_hours"]
            for course in courses
        ),

        "mandatory_credits": sum(
            course["credit_hours"]
            for course in mandatory_courses
        ),

        "schedulable_credits": sum(
            course["credit_hours"]
            for course in schedulable_courses
        ),

        "candidate_section_count": len(
            all_sections
        ),

        "current_section_count": (
            current_section_count
        ),

        "alternative_section_count": (
            len(all_sections)
            - current_section_count
        ),

        "candidate_session_count": (
            candidate_session_count
        ),

        "missing_mandatory_courses": (
            missing_mandatory_courses
        ),

        "unavailable_optional_courses": (
            unavailable_optional_courses
        ),

        "blocking_reasons": blocking_reasons,

        "ready_for_optimization": (
            not blocking_reasons
        )
    }


def build_current_course_candidates(
    connection,
    student_id
):
    """
    Build the complete candidate pool for the
    Optimize Current Courses mode.

    Preserve actual academic enrollments and report
    discrepancies with imported registrations.

    This function does not generate a timetable
    or modify any database records.
    """

    profile = get_student_profile(
        connection,
        student_id
    )

    timetable = get_published_timetable(
        connection
    )

    semester = resolve_academic_semester(
        profile,
        timetable
    )

    timetable_id = timetable["timetable_id"]

    courses = prepare_current_courses(
        connection,
        student_id,
        profile,
        timetable
    )

    registrations = get_current_registrations(
        connection,
        student_id,
        timetable_id
    )

    discrepancies = compare_course_assignments(
        courses,
        registrations
    )

    courses = attach_available_sections(
        connection,
        student_id,
        timetable_id,
        courses
    )

    summary = summarize_candidate_pool(
        courses
    )

    warnings = []

    if discrepancies["missing_from_timetable"]:
        warnings.append({
            "code": "ACADEMIC_COURSES_NOT_ASSIGNED",
            "message": (
                "Some academic courses are missing "
                "from imported timetable assignments."
            ),
            "course_ids": discrepancies[
                "missing_from_timetable"
            ]
        })

    if discrepancies["extra_in_timetable"]:
        warnings.append({
            "code": "EXTRA_TIMETABLE_COURSES",
            "message": (
                "Some imported timetable courses "
                "are not current academic enrollments."
            ),
            "course_ids": discrepancies[
                "extra_in_timetable"
            ]
        })

    if discrepancies[
        "duplicate_course_registrations"
    ]:
        warnings.append({
            "code": "DUPLICATE_REGISTRATIONS",
            "message": (
                "Some courses have multiple imported "
                "section registrations."
            ),
            "course_ids": discrepancies[
                "duplicate_course_registrations"
            ]
        })

    if summary["missing_mandatory_courses"]:
        warnings.append({
            "code": "MANDATORY_COURSES_UNAVAILABLE",
            "message": (
                "Optimization cannot proceed because "
                "some mandatory courses have no "
                "valid scheduling alternatives."
            ),
            "course_ids": summary[
                "missing_mandatory_courses"
            ]
        })

    if not courses:
        warnings.append({
            "code": "NO_CURRENT_ENROLLMENTS",
            "message": (
                "No academic enrollments were found "
                "for the selected academic period."
            ),
            "course_ids": []
        })

    return {
        "mode": MODE_CURRENT,
        "student_id": student_id,
        "profile": profile,
        "timetable": timetable,
        "academic_semester": semester,
        "courses": courses,
        "summary": summary,
        "discrepancies": discrepancies,
        "warnings": warnings
    }


def prepare_recommended_courses(
    connection,
    student_id
):
    """
    Prepare eligible recommendations for the
    Plan Recommended Courses mode.

    Reuse the existing academic recommender without
    changing its eligibility rules, scores or ranking.

    Recommended courses remain optional scheduling
    candidates, including curriculum-required courses.
    """

    recommender = SISCourseRecommender()

    result = recommender.recommend(
        connection,
        student_id,
        top_n=None
    )

    recommendations = result["recommendations"]

    if len(recommendations) != result["eligible_courses"]:
        raise CandidateDataError(
            "Incomplete eligible recommendation pool."
        )

    courses = []
    seen_course_ids = set()

    for recommendation in recommendations:

        course_id = recommendation["course_id"]
        course_name = recommendation["course_name"]
        credit_hours = recommendation["credit_hours"]
        course_year = recommendation["academic_year"]

        if not course_id or not course_name:
            raise CandidateDataError(
                f"Missing recommendation metadata: "
                f"{course_id}"
            )

        if course_id in seen_course_ids:
            raise CandidateDataError(
                f"Duplicate recommended course: "
                f"{course_id}"
            )

        if credit_hours is None or credit_hours <= 0:
            raise CandidateDataError(
                f"Invalid credit hours for {course_id}"
            )

        # CP-SAT requires integer credit coefficients.
        if credit_hours % 1 != 0:
            raise CandidateDataError(
                f"Non-integer credit hours for {course_id}"
            )

        if course_year not in (1, 2, 3, 4):
            raise CandidateDataError(
                f"Invalid academic year for {course_id}"
            )

        seen_course_ids.add(course_id)

        # Preserve all original recommendation metadata.
        prepared_course = dict(recommendation)

        prepared_course["credit_hours"] = int(
            credit_hours
        )

        prepared_course["is_mandatory"] = False

        prepared_course["source"] = (
            "course_recommender"
        )

        prepared_course["sections"] = []

        courses.append(prepared_course)

    return courses



def build_recommended_course_candidates(
    connection,
    student_id
):
    """
    Build the complete candidate pool for the
    Plan Recommended Courses mode.

    Preserve academic recommendation metadata
    and report unavailable scheduling candidates.

    This function does not generate a timetable
    or modify any database records.
    """

    profile = get_student_profile(
        connection,
        student_id
    )

    timetable = get_published_timetable(
        connection
    )

    semester = resolve_academic_semester(
        profile,
        timetable
    )

    timetable_id = timetable["timetable_id"]

       # Verify that the student's curriculum is supported.
    department = profile["department"]

    if (
        department
        not in SISCourseRecommender.PROGRAM_MAPPING
    ):
        raise UnsupportedCurriculumError(
            "Recommended timetable planning is "
            "unavailable because the student's "
            "official curriculum is not supported."
        )

    courses = prepare_recommended_courses(
        connection,
        student_id
    )

    courses = attach_available_sections(
        connection,
        student_id,
        timetable_id,
        courses
    )

    summary = summarize_candidate_pool(
        courses
    )

    selectable_courses = [
        course for course in courses
        if course["sections"]
    ]

    warnings = []

    if not courses:
        warnings.append({
            "code": "NO_ELIGIBLE_RECOMMENDATIONS",
            "message": (
                "No academically eligible course "
                "recommendations were found."
            ),
            "course_ids": []
        })

    if summary["unavailable_optional_courses"]:
        warnings.append({
            "code": "RECOMMENDED_COURSES_UNAVAILABLE",
            "message": (
                "Some recommended courses have no "
                "valid scheduling alternatives."
            ),
            "course_ids": summary[
                "unavailable_optional_courses"
            ]
        })

    if courses and not selectable_courses:
        warnings.append({
            "code": "NO_SCHEDULABLE_RECOMMENDATIONS",
            "message": (
                "None of the eligible recommended "
                "courses have available sections."
            ),
            "course_ids": sorted(
                course["course_id"]
                for course in courses
            )
        })

    return {
        "mode": MODE_RECOMMENDED,
        "student_id": student_id,
        "profile": profile,
        "timetable": timetable,
        "academic_semester": semester,
        "courses": courses,
        "selectable_courses": selectable_courses,
        "summary": summary,
        "discrepancies": None,
        "warnings": warnings
    }
