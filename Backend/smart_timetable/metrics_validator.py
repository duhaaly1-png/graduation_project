"""
Personal timetable metrics and independent validation.

Adapted from the original timetable recommender.
All operations are read-only and performed in memory.
"""

from collections import defaultdict
from datetime import time
from math import isfinite
from typing import Any

from .schemas import (
    DAY_ORDER,
    MAX_PLANNING_CREDITS,
)


PERIOD_AFFINITY_SET = {
    "Morning": {1, 2},
    "Afternoon": {2, 3},
    "Evening": {3, 4},
    "Any": {1, 2, 3, 4},
}


CAMPUS_TRANSITION_MINUTES = 15


class ScheduleValidationError(ValueError):
    """Generated timetable failed independent validation."""


def require(condition, message):

    if not condition:

        raise ScheduleValidationError(message)


def _to_minutes(value):

    try:

        parsed = (
            value
            if isinstance(value, time)
            else time.fromisoformat(str(value))
        )

        require(
            parsed.second == 0
            and parsed.microsecond == 0,
            "Unexpected sub-minute timetable precision.",
        )

        return parsed.hour * 60 + parsed.minute

    except (ValueError, TypeError) as exc:

        raise ScheduleValidationError(
            f"Invalid timetable time: {value}"
        ) from exc


# ============================================================
# SCHEDULE QUALITY METRICS
# ============================================================


def compute_schedule_metrics(
    sessions: list[dict[str, Any]],
    preferred_period: str = "Any",
    preferred_days_off: list[str] | None = None,
) -> dict[str, Any]:

    require(
        preferred_period in PERIOD_AFFINITY_SET,
        "Invalid preferred period.",
    )

    days_off = set(preferred_days_off or [])

    require(
        days_off.issubset(DAY_ORDER),
        "Invalid preferred day off.",
    )

    course_credits = {}

    course_matches = {}

    by_day = defaultdict(list)

    lectures = 0

    labs = 0

    preference_hits = 0

    preferred_periods = PERIOD_AFFINITY_SET[
        preferred_period
    ]

    occupied_slots = set()

    seen_session_ids = set()

    for session in sessions:

        session_id = session["session_id"]

        require(
            session_id not in seen_session_ids,
            f"Duplicate session: {session_id}",
        )

        seen_session_ids.add(session_id)

        course_id = session["course_id"]

        credits = session["credits"]

        require(
            type(credits) is int and credits > 0,
            f"Invalid course credits: {course_id}",
        )

        if course_id in course_credits:

            require(
                course_credits[course_id] == credits,
                f"Inconsistent credits: {course_id}",
            )

        course_credits[course_id] = credits

        # Never fabricate curriculum match percentages.

        match = session.get("match_percentage")

        if match is not None:

            require(
                not isinstance(match, (bool, str))
                and isfinite(float(match))
                and 0 <= float(match) <= 100,
                f"Invalid curriculum match: {course_id}",
            )

            match = float(match)

        if course_id in course_matches:

            require(
                course_matches[course_id] == match,
                f"Inconsistent curriculum match: {course_id}",
            )

        course_matches[course_id] = match

        session_type = session["session_type"]

        require(
            session_type in ("Lecture", "Lab"),
            f"Invalid session type: {session_id}",
        )

        if session_type == "Lecture":

            lectures += 1

        else:

            labs += 1

        day = session["day_of_week"]

        period = session["period"]

        require(
            day in DAY_ORDER
            and type(period) is int
            and period in (1, 2, 3, 4),
            f"Invalid academic slot: {session_id}",
        )

        slot = (day, period)

        require(
            slot not in occupied_slots,
            f"Overlapping timetable slot: {slot}",
        )

        occupied_slots.add(slot)

        if period in preferred_periods:

            preference_hits += 1

        start = _to_minutes(session["start_time"])

        end = _to_minutes(session["end_time"])

        require(
            end > start,
            f"Invalid session duration: {session_id}",
        )

        by_day[day].append((start, end))

    total_gap_minutes = 0

    max_daily_sessions = 0

    max_daily_minutes = 0

    total_teaching_minutes = 0

    for day, intervals in by_day.items():

        intervals.sort()

        daily_minutes = sum(
            end - start
            for start, end in intervals
        )

        total_teaching_minutes += daily_minutes

        max_daily_minutes = max(
            max_daily_minutes,
            daily_minutes,
        )

        max_daily_sessions = max(
            max_daily_sessions,
            len(intervals),
        )

        for index in range(1, len(intervals)):

            previous_end = intervals[index - 1][1]

            current_start = intervals[index][0]

            require(
                current_start >= previous_end,
                f"Actual time overlap on {day}",
            )

            total_gap_minutes += max(
                0,
                current_start
                - previous_end
                - CAMPUS_TRANSITION_MINUTES,
            )

    total_sessions = len(sessions)

    preference_match_pct = (
        round(
            preference_hits / total_sessions * 100,
            1,
        )
        if total_sessions
        else 0.0
    )

    # Calculate syllabus fit only if every selected
    # course has a real recommendation percentage.

    syllabus_fit_pct = None

    if course_matches and all(
        match is not None
        for match in course_matches.values()
    ):

        syllabus_fit_pct = round(
            sum(course_matches.values())
            / len(course_matches),
            1,
        )

    active_days = [
        day
        for day in DAY_ORDER
        if day in by_day
    ]

    actual_days_off = [
        day
        for day in DAY_ORDER
        if day not in by_day
    ]

    violated_days_off = [
        day
        for day in active_days
        if day in days_off
    ]

    return {
        "unique_courses": len(course_credits),
        "total_credits": sum(course_credits.values()),
        "total_sessions": total_sessions,
        "lectures": lectures,
        "labs": labs,
        "active_days": len(active_days),
        "study_days": active_days,
        "actual_days_off": actual_days_off,
        "preferred_days_off_violated": violated_days_off,
        "total_gap_minutes": total_gap_minutes,
        "max_daily_sessions": max_daily_sessions,
        "max_daily_hours": round(
            max_daily_minutes / 60,
            2,
        ),
        "total_teaching_hours": round(
            total_teaching_minutes / 60,
            2,
        ),
        "preference_match_pct": preference_match_pct,
        "syllabus_fit_pct": syllabus_fit_pct,
    }


# ============================================================
# INDEPENDENT GENERATED OPTION VALIDATION
# ============================================================


def validate_schedule_option(
    solver_input,
    option: dict[str, Any],
) -> dict[str, Any]:

    selected_ids = option["selected_section_ids"]

    require(
        bool(selected_ids),
        "Empty timetable option.",
    )

    require(
        len(selected_ids) == len(set(selected_ids)),
        "Duplicate selected sections.",
    )

    expected_sessions = {}

    selected_courses = set()

    preferences = solver_input.preferences

    excluded_ids = set(
        preferences.excluded_section_ids
    )

    for section_id in selected_ids:

        require(
            section_id in solver_input.sec_meta,
            f"Unknown selected section: {section_id}",
        )

        require(
            section_id not in excluded_ids,
            f"Excluded section selected: {section_id}",
        )

        metadata = solver_input.sec_meta[section_id]

        course_id = metadata["course_id"]

        require(
            course_id not in selected_courses,
            f"Multiple sections selected: {course_id}",
        )

        selected_courses.add(course_id)

        require(
            course_id in solver_input.course_credits,
            f"Ineligible course: {course_id}",
        )

        if not preferences.allow_group_mixing:

            require(
                metadata["group_number"]
                == solver_input.home_group,
                "Home-group restriction violated.",
            )

        # Independently recalculate section capacity.

        max_capacity = metadata["max_capacity"]

        enrolled_count = metadata["enrolled_count"]

        is_held = metadata["is_current_section"]

        require(
            type(max_capacity) is int
            and max_capacity > 0
            and type(enrolled_count) is int
            and enrolled_count >= 0
            and type(is_held) is bool,
            f"Invalid section capacity: {section_id}",
        )

        require(
            enrolled_count + (0 if is_held else 1)
            <= max_capacity,
            f"Section capacity exceeded: {section_id}",
        )

        section_sessions = (
            solver_input.sec_rows_by_id[section_id]
        )

        lecture_count = sum(
            session["session_type"] == "Lecture"
            for session in section_sessions
        )

        lab_count = sum(
            session["session_type"] == "Lab"
            for session in section_sessions
        )

        require(
            lecture_count == 1
            and lab_count == metadata["has_lab"]
            and len(section_sessions)
            == lecture_count + lab_count,
            f"Incomplete section sessions: {section_id}",
        )

        for session in section_sessions:

            session_id = session["session_id"]

            require(
                session["section_id"] == section_id
                and session["course_id"] == course_id,
                f"Session ownership mismatch: {session_id}",
            )

            require(
                session["credits"]
                == solver_input.course_credits[course_id],
                f"Session credit mismatch: {session_id}",
            )

            require(
                session_id not in expected_sessions,
                f"Duplicate expected session: {session_id}",
            )

            # Independently recalculate classroom capacity.

            room_capacity = session["room_capacity"]

            occupied = session["room_occupied_seats"]

            already_in_activity = session[
                "student_already_in_activity"
            ]

            require(
                type(room_capacity) is int
                and room_capacity > 0
                and type(occupied) is int
                and occupied >= 0
                and type(already_in_activity) is bool,
                f"Invalid room capacity: {session_id}",
            )

            require(
                occupied
                + (0 if already_in_activity else 1)
                <= room_capacity,
                f"Classroom capacity exceeded: {session_id}",
            )

            expected_room_type = (
                "Lecture Hall"
                if session["session_type"] == "Lecture"
                else "Computer Lab"
            )

            require(
                session["room_type"] == expected_room_type,
                f"Incorrect room type: {session_id}",
            )

            expected_sessions[session_id] = session

    actual_sessions = option["sessions"]

    require(
        len(actual_sessions) == len(expected_sessions),
        "Missing or extra timetable sessions.",
    )

    actual_session_ids = set()

    for session in actual_sessions:

        session_id = session["session_id"]

        require(
            session_id not in actual_session_ids,
            f"Duplicate output session: {session_id}",
        )

        actual_session_ids.add(session_id)

        require(
            session_id in expected_sessions,
            f"Unexpected output session: {session_id}",
        )

        require(
            session == expected_sessions[session_id],
            f"Output session differs from candidate: {session_id}",
        )

    require(
        actual_session_ids == set(expected_sessions),
        "Output session set mismatch.",
    )

    require(
        sorted(selected_courses)
        == sorted(option["selected_course_ids"]),
        "Selected course list mismatch.",
    )

    metrics = compute_schedule_metrics(
        actual_sessions,
        preferred_period=preferences.preferred_period,
        preferred_days_off=preferences.preferred_days_off,
    )

    expected_credits = sum(
        solver_input.course_credits[course_id]
        for course_id in selected_courses
    )

    require(
        metrics["total_credits"]
        == expected_credits
        == option["total_credits"],
        "Total credits mismatch.",
    )

    require(
        metrics["active_days"] == option["active_days"],
        "Active day count mismatch.",
    )

    if solver_input.mode == "current_courses":

        require(
            selected_courses
            == solver_input.mandatory_course_ids,
            "Mandatory academic courses not preserved.",
        )

        require(
            option["credit_deviation"] is None,
            "Unexpected current-mode credit deviation.",
        )

        require(
            metrics["syllabus_fit_pct"] is None,
            "Unexpected current-mode curriculum score.",
        )

    elif solver_input.mode == "recommended_courses":

        from .schemas import DEFAULT_TARGET_CREDITS

        target = (
            preferences.target_credits
            if preferences.target_credits is not None
            else DEFAULT_TARGET_CREDITS
        )

        require(
            1 <= expected_credits <= MAX_PLANNING_CREDITS,
            "Planning credit limit violated.",
        )

        require(
            selected_courses.issubset(
                solver_input.course_scores
            ),
            "Unrecommended academic course selected.",
        )

        require(
            option["credit_deviation"]
            == abs(expected_credits - target),
            "Credit deviation mismatch.",
        )

        require(
            metrics["syllabus_fit_pct"] is not None,
            "Missing curriculum match percentages.",
        )

    else:

        raise ScheduleValidationError(
            "Unsupported optimization mode."
        )

    return {
        "passed": True,
        "conflict_free": True,
        "capacity_safe": True,
        "complete_sessions": True,
        "course_selection_valid": True,
        "credit_constraints_satisfied": True,
        "group_restrictions_satisfied": True,
        "section_exclusions_satisfied": True,
        "metrics": metrics,
    }


# ============================================================
# OPTION DECORATION FOR THE STUDENT INTERFACE
# ============================================================


def enrich_schedule_option(
    solver_input,
    option: dict[str, Any],
) -> dict[str, Any]:

    from copy import deepcopy

    result = deepcopy(option)

    validation = validate_schedule_option(
        solver_input,
        result,
    )

    metrics = validation.pop("metrics")

    result["metrics"] = metrics

    result["validation"] = validation

    titles = {
        1: "Top AI Match",
        2: "Alternative Layout",
        3: "Flexible Option",
    }

    result["title"] = titles.get(
        result["rank"],
        "Timetable Option",
    )

    result["badges"] = [
        {
            "icon": "shield",
            "title": "Conflict-Free Verified",
            "text": "No overlapping lectures or labs.",
            "color": "emerald",
        },
        {
            "icon": "zap",
            "title": "Gap Optimization",
            "text": (
                f'{metrics["total_gap_minutes"]} '
                "minutes of weekly campus idle gaps."
            ),
            "color": (
                "emerald"
                if metrics["total_gap_minutes"] <= 60
                else "amber"
            ),
        },
        {
            "icon": "scale",
            "title": "Workload Balance",
            "text": (
                f'{metrics["active_days"]} study days, '
                f'{metrics["max_daily_hours"]} '
                "maximum daily teaching hours."
            ),
            "color": (
                "blue"
                if metrics["max_daily_hours"] <= 6
                else "amber"
            ),
        },
    ]

    if solver_input.preferences.preferred_period != "Any":

        result["badges"].append({
            "icon": "target",
            "title": "Study Period Alignment",
            "text": (
                f'{metrics["preference_match_pct"]}% '
                "preferred period alignment."
            ),
            "color": "purple",
        })

    if metrics["syllabus_fit_pct"] is not None:

        result["badges"].append({
            "icon": "book",
            "title": "Curriculum Match",
            "text": (
                f'{metrics["syllabus_fit_pct"]}% '
                "average course recommendation match."
            ),
            "color": "purple",
        })

    return result