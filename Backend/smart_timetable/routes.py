"""
Authenticated Smart Timetable API endpoints for UniMate.

All timetable operations are read-only.
Optimization results are advisory and independently validated.
"""

import logging

from contextlib import contextmanager
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from auth import get_current_user

from .schemas import PersonalOptimizationRequest

from .repository import (
    read_only_connection,
    get_student_profile,
    get_published_timetable,
    get_current_enrolled_courses,
    get_current_registrations,
    compare_course_assignments,
    get_personal_timetable_sessions,
    get_group_timetable_filters,
    get_group_timetable_sessions,
    StudentNotFoundError,
    SchedulingProfileNotFoundError,
    TimetableNotFoundError,
)

from .recommender_adapter import (
    resolve_academic_semester,
    UnsupportedCurriculumError,
    UnsupportedSemesterError,
    CandidateDataError,
)

from .personal_solver import (
    optimize_personal_schedule,
    SolverInputError,
)

from .metrics_validator import ScheduleValidationError


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/students/{student_id}/timetable",
    tags=["Smart Timetable"],
)


# ============================================================
# AUTHENTICATION AND AUTHORIZATION
# ============================================================


def authorize_timetable_student(
    student_id: str,
    current_user: dict = Depends(get_current_user),
) -> str:
    """
    Reuse UniMate's existing authentication model.

    Only active students may access their own timetable API.
    """

    try:

        with read_only_connection() as connection:

            account = connection.execute(
                text("""
                    SELECT role
                    FROM user_accounts
                    WHERE user_id = :user_id
                      AND is_active = TRUE
                """),
                {
                    "user_id": current_user["user_id"],
                },
            ).mappings().first()

            if (
                account is None
                or account["role"] != current_user["role"]
            ):

                raise HTTPException(
                    status_code=401,
                    detail="Account is inactive or invalid",
                )

            if (
                current_user["role"] != "student"
                or current_user["user_id"] != student_id
            ):

                raise HTTPException(
                    status_code=403,
                    detail="Access denied",
                )

    except SQLAlchemyError:

        logger.exception(
            "Smart Timetable account verification failed."
        )

        raise HTTPException(
            status_code=503,
            detail="Unable to verify student account",
        )

    return student_id


# ============================================================
# CENTRALIZED ERROR HANDLING
# ============================================================


@contextmanager
def timetable_error_handler():

    try:

        yield

    except HTTPException:

        raise

    except StudentNotFoundError:

        raise HTTPException(
            status_code=404,
            detail="Student not found",
        )

    except SchedulingProfileNotFoundError:

        raise HTTPException(
            status_code=404,
            detail="Smart Timetable is unavailable for this student",
        )

    except TimetableNotFoundError:

        raise HTTPException(
            status_code=404,
            detail="No published timetable is available",
        )

    except UnsupportedCurriculumError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc),
        )

    except UnsupportedSemesterError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc),
        )

    except (
        CandidateDataError,
        SolverInputError,
        ScheduleValidationError,
    ):

        logger.exception(
            "Smart Timetable data or solution validation failed."
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Timetable validation failed. "
                "No unverified timetable has been returned."
            ),
        )

    except SQLAlchemyError:

        logger.exception(
            "Smart Timetable database operation failed."
        )

        raise HTTPException(
            status_code=503,
            detail="Timetable service is temporarily unavailable",
        )

    except Exception:

        logger.exception(
            "Unexpected Smart Timetable error."
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to process timetable request",
        )


# ============================================================
# PUBLISHED TIMETABLE PROTECTION
# ============================================================


def require_published_timetable(connection):

    timetable = get_published_timetable(connection)

    if not timetable["constraint_audit_passed"]:

        raise HTTPException(
            status_code=503,
            detail=(
                "The published timetable has not passed "
                "its constraint audit."
            ),
        )

    return timetable


# ============================================================
# IMPORTED PERSONAL TIMETABLE DIAGNOSTICS
# ============================================================


def find_personal_conflicts(sessions):
    """
    Detect overlapping slots in imported registrations.

    Unlike optimized schedules, imported registrations
    may contain existing conflicts.
    """

    occupied_slots = defaultdict(list)

    for session in sessions:

        slot = (
            session["day_of_week"],
            session["period"],
        )

        occupied_slots[slot].append({
            "session_id": session["session_id"],
            "section_id": session["section_id"],
            "course_id": session["course_id"],
            "course_name": session["course_name"],
            "session_type": session["session_type"],
        })

    conflicts = []

    for (day, period), entries in occupied_slots.items():

        if len(entries) > 1:

            conflicts.append({
                "day_of_week": day,
                "period": period,
                "sessions": entries,
            })

    return conflicts


def summarize_sessions(sessions):

    course_credits = {}

    for session in sessions:

        course_id = session["course_id"]

        course_credits[course_id] = session["credit_hours"]

    return {
        "unique_courses": len(course_credits),
        "total_credits": sum(course_credits.values()),
        "total_sessions": len(sessions),
        "lectures": sum(
            session["session_type"] == "Lecture"
            for session in sessions
        ),
        "labs": sum(
            session["session_type"] == "Lab"
            for session in sessions
        ),
        "active_days": len({
            session["day_of_week"]
            for session in sessions
        }),
    }


# ============================================================
# ENDPOINT 1: MY TIMETABLE
# ============================================================


@router.get("")
def get_my_timetable(
    student_id: str = Depends(authorize_timetable_student),
):
    """
    Retrieve the student's imported timetable registrations.

    Academic enrollment discrepancies are explicitly reported.
    """

    with timetable_error_handler():

        with read_only_connection() as connection:

            profile = get_student_profile(
                connection,
                student_id,
            )

            timetable = require_published_timetable(
                connection
            )

            timetable_id = timetable["timetable_id"]

            academic_semester = resolve_academic_semester(
                profile,
                timetable,
            )

            enrolled_courses = get_current_enrolled_courses(
                connection,
                student_id,
                timetable["academic_year"],
                academic_semester,
            )

            registrations = get_current_registrations(
                connection,
                student_id,
                timetable_id,
            )

            sessions = get_personal_timetable_sessions(
                connection,
                student_id,
                timetable_id,
            )

            discrepancies = compare_course_assignments(
                enrolled_courses,
                registrations,
            )

        conflicts = find_personal_conflicts(sessions)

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
                ],
            })

        if discrepancies["extra_in_timetable"]:

            warnings.append({
                "code": "EXTRA_TIMETABLE_COURSES",
                "message": (
                    "Some imported timetable courses are "
                    "not current academic enrollments."
                ),
                "course_ids": discrepancies[
                    "extra_in_timetable"
                ],
            })

        if discrepancies["duplicate_course_registrations"]:

            warnings.append({
                "code": "DUPLICATE_REGISTRATIONS",
                "message": (
                    "Some courses have multiple imported "
                    "section registrations."
                ),
                "course_ids": discrepancies[
                    "duplicate_course_registrations"
                ],
            })

        if conflicts:

            warnings.append({
                "code": "TIMETABLE_CONFLICTS",
                "message": (
                    "The imported timetable contains "
                    "overlapping sessions."
                ),
            })

        if not sessions:

            warnings.append({
                "code": "NO_TIMETABLE_SESSIONS",
                "message": (
                    "No imported timetable sessions "
                    "were found for this student."
                ),
            })

        return {
            "success": True,
            "student_id": student_id,
            "source": "imported_registrations",
            "profile": profile,
            "timetable": timetable,
            "academic_semester": academic_semester,
            "sessions": sessions,
            "summary": summarize_sessions(sessions),
            "academic_summary": {
                "course_count": len(enrolled_courses),
                "total_credits": sum(
                    course["credit_hours"]
                    for course in enrolled_courses
                ),
            },
            "discrepancies": discrepancies,
            "conflicts": conflicts,
            "conflict_free": not conflicts,
            "warnings": warnings,
            "read_only": True,
        }


# ============================================================
# ENDPOINT 2: AVAILABLE GROUP FILTERS
# ============================================================


@router.get("/filters")
def get_timetable_filters(
    student_id: str = Depends(authorize_timetable_student),
):
    """
    Return published department, year, group and subgroup
    combinations for the All Groups interface.
    """

    with timetable_error_handler():

        with read_only_connection() as connection:

            profile = get_student_profile(
                connection,
                student_id,
            )

            timetable = require_published_timetable(
                connection
            )

            departments = get_group_timetable_filters(
                connection,
                timetable["timetable_id"],
            )

        return {
            "success": True,
            "student_id": student_id,
            "timetable": timetable,
            "departments": departments,
            "default_selection": {
                "department_id": profile["department_id"],
                "year_level": profile["year_level"],
                "group_number": profile["home_group_number"],
                "subgroup": profile["home_lab_subgroup"],
            },
            "read_only": True,
        }


# ============================================================
# ENDPOINT 3: ALL GROUPS
# ============================================================


@router.get("/groups")
def get_all_groups_timetable(
    department_id: str = Query(...),
    year_level: int = Query(..., ge=1, le=4),
    group_number: int = Query(..., ge=1),
    subgroup: str = Query("All"),
    student_id: str = Depends(authorize_timetable_student),
):
    """
    Browse a published academic group timetable.

    This endpoint does not expose personal student registrations.
    """

    with timetable_error_handler():

        with read_only_connection() as connection:

            get_student_profile(
                connection,
                student_id,
            )

            timetable = require_published_timetable(
                connection
            )

            try:

                sessions = get_group_timetable_sessions(
                    connection=connection,
                    timetable_id=timetable["timetable_id"],
                    department_id=department_id,
                    year_level=year_level,
                    group_number=group_number,
                    subgroup=subgroup,
                )

            except ValueError as exc:

                raise HTTPException(
                    status_code=422,
                    detail=str(exc),
                )

        return {
            "success": True,
            "student_id": student_id,
            "source": "published_group_timetable",
            "timetable": timetable,
            "selection": {
                "department_id": department_id,
                "year_level": year_level,
                "group_number": group_number,
                "subgroup": subgroup,
            },
            "sessions": sessions,
            "summary": summarize_sessions(sessions),
            "read_only": True,
            "notice": (
                "This is a published group timetable. "
                "The All subgroup view may contain alternative "
                "lab sessions and is not a personal schedule."
            ),
        }


# ============================================================
# ENDPOINT 4: AI RECOMMENDED TIMETABLE
# ============================================================


@router.post("/optimize")
def optimize_student_timetable(
    request: PersonalOptimizationRequest,
    student_id: str = Depends(authorize_timetable_student),
):
    """
    Generate up to three independently validated
    personalized timetable options.
    """

    with timetable_error_handler():

        result = optimize_personal_schedule(
            student_id=student_id,
            mode=request.mode,
            preferences=request.preferences,
            max_options=3,
            time_limit_s=0.5,
        )

        # Check the audit flag from the exact timetable
        # snapshot used by the optimization engine.

        if not result["timetable"]["constraint_audit_passed"]:

            raise HTTPException(
                status_code=503,
                detail=(
                    "The published timetable has not passed "
                    "its constraint audit."
                ),
            )

        if result["success"]:

            result["message"] = (
                "Personalized timetable options generated "
                "and independently validated."
            )

        elif result["solver_status"] == "INFEASIBLE":

            result["message"] = (
                "No conflict-free timetable satisfies all "
                "required constraints and available sections. "
                "Your academic enrollments have not been changed."
            )

        elif result["solver_status"] == "UNKNOWN":

            result["message"] = (
                "The optimizer reached its search limit "
                "without finding a verified timetable. "
                "Please try again."
            )

        else:

            raise HTTPException(
                status_code=500,
                detail="Unexpected optimization result",
            )

        return result