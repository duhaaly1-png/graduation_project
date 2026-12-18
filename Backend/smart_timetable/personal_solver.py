"""
Personal CP-SAT timetable optimizer for UniMate.

Adapted from the original graduation project
personal timetable optimization algorithm.

Database retrieval and academic eligibility are handled
by the repository and Course Recommender adapter.
"""

from dataclasses import dataclass
from typing import Any

from ortools.sat.python import cp_model

from .schemas import (
    OptimizationMode,
    PreferenceProfile,
    DAY_ORDER,
    DEFAULT_TARGET_CREDITS,
    MAX_PLANNING_CREDITS,
)


# --------------------------------------------------
# Academic timetable constants
# --------------------------------------------------

DAY_TO_IDX = {
    day: index
    for index, day in enumerate(DAY_ORDER)
}

PERIODS = (1, 2, 3, 4)

MAX_OPTIONS = 3

DEFAULT_TIME_LIMIT_SECONDS = 0.5


# --------------------------------------------------
# Solver input exceptions
# --------------------------------------------------

class SolverInputError(ValueError):
    """Invalid or inconsistent optimization input."""


# --------------------------------------------------
# Internal CP-SAT input contract
# --------------------------------------------------

@dataclass
class PersonalSolverInput:

    mode: OptimizationMode

    student_id: str

    timetable_id: str

    home_group: int

    preferences: PreferenceProfile

    mandatory_course_ids: set[str]

    course_credits: dict[str, int]

    course_scores: dict[str, int]

    sec_rows_by_id: dict[
        str,
        list[dict[str, Any]],
    ]

    sec_meta: dict[
        str,
        dict[str, Any],
    ]


    # --------------------------------------------------
# Candidate pool transformation
# --------------------------------------------------

def prepare_solver_input(
    candidate_pool: dict[str, Any],
    preferences: PreferenceProfile,
) -> PersonalSolverInput:
    """
    Transform a prepared UniMate candidate pool into
    the original CP-SAT section-based input structure.

    This function does not access or modify the database.
    """

    from copy import deepcopy

    from .schemas import PersonalOptimizationRequest

    # Revalidate preferences at the solver boundary.

    request = PersonalOptimizationRequest.model_validate({
        "mode": candidate_pool["mode"],
        "preferences": preferences.model_dump(),
    })

    mode = request.mode

    student_id = candidate_pool["student_id"]

    timetable_id = candidate_pool["timetable"]["timetable_id"]

    home_group = candidate_pool["profile"]["home_group_number"]

    if not isinstance(student_id, str) or not student_id.strip():

        raise SolverInputError(
            "Invalid student identity."
        )

    if not isinstance(timetable_id, str) or not timetable_id.strip():

        raise SolverInputError(
            "Invalid timetable identity."
        )

    if type(home_group) is not int or home_group not in (1, 2, 3):

        raise SolverInputError(
            "Invalid student home group."
        )

    mandatory_course_ids = set()

    course_credits = {}

    course_scores = {}

    sec_rows_by_id = {}

    sec_meta = {}

    seen_section_ids = set()

    seen_session_ids = set()

    # Transform every academic candidate.

    for course in candidate_pool["courses"]:

        course_id = course["course_id"]

        credits = course["credit_hours"]

        is_mandatory = course["is_mandatory"]

        if not isinstance(course_id, str) or not course_id.strip():

            raise SolverInputError(
                "Invalid candidate course ID."
            )

        if course_id in course_credits:

            raise SolverInputError(
                f"Duplicate candidate course: {course_id}"
            )

        if (
            credits is None
            or isinstance(credits, bool)
            or credits <= 0
            or credits % 1 != 0
        ):

            raise SolverInputError(
                f"Invalid credits for course: {course_id}"
            )

        if type(is_mandatory) is not bool:

            raise SolverInputError(
                f"Invalid mandatory flag: {course_id}"
            )

        if mode == "current_courses" and not is_mandatory:

            raise SolverInputError(
                f"Current course must be mandatory: {course_id}"
            )

        if mode == "recommended_courses" and is_mandatory:

            raise SolverInputError(
                f"Recommended course cannot be mandatory: {course_id}"
            )

        course_credits[course_id] = int(credits)

        if is_mandatory:

            mandatory_course_ids.add(course_id)

        # Preserve actual recommendation scores only.

        if mode == "recommended_courses":

            score = course.get("score")

            if (
                score is None
                or isinstance(score, bool)
                or score < 0
                or score % 1 != 0
            ):

                raise SolverInputError(
                    f"Invalid recommendation score: {course_id}"
                )

            course_scores[course_id] = int(score)

        # Transform available sections.

        for section in course["sections"]:

            section_id = section["section_id"]

            if (
                not isinstance(section_id, str)
                or not section_id.strip()
            ):

                raise SolverInputError(
                    "Invalid candidate section ID."
                )

            if section_id in seen_section_ids:

                raise SolverInputError(
                    f"Duplicate candidate section: {section_id}"
                )

            seen_section_ids.add(section_id)

            if section["course_id"] != course_id:

                raise SolverInputError(
                    f"Section course mismatch: {section_id}"
                )

            if section["credit_hours"] != credits:

                raise SolverInputError(
                    f"Section credit mismatch: {section_id}"
                )

            if (
                type(section["group_number"]) is not int
                or section["group_number"] not in (1, 2, 3)
            ):

                raise SolverInputError(
                    f"Invalid section group: {section_id}"
                )

            sessions = section["sessions"]

            if not sessions:

                raise SolverInputError(
                    f"Section has no sessions: {section_id}"
                )

            lecture_count = 0

            lab_count = 0

            occupied_slots = set()

            prepared_sessions = []

            for session in sessions:

                session_id = session["session_id"]

                if (
                    not isinstance(session_id, str)
                    or not session_id.strip()
                ):

                    raise SolverInputError(
                        "Invalid session identity."
                    )

                if session_id in seen_session_ids:

                    raise SolverInputError(
                        f"Duplicate session: {session_id}"
                    )

                seen_session_ids.add(session_id)

                if session["section_id"] != section_id:

                    raise SolverInputError(
                        f"Session section mismatch: {session_id}"
                    )

                if session["course_id"] != course_id:

                    raise SolverInputError(
                        f"Session course mismatch: {session_id}"
                    )

                day = session["day_of_week"]

                period = session["period"]

                if (
                    day not in DAY_TO_IDX
                    or type(period) is not int
                    or period not in PERIODS
                ):

                    raise SolverInputError(
                        f"Invalid session time: {session_id}"
                    )

                slot = (day, period)

                if slot in occupied_slots:

                    raise SolverInputError(
                        f"Overlapping sessions within section: {section_id}"
                    )

                occupied_slots.add(slot)

                session_type = session["session_type"]

                if session_type == "Lecture":

                    lecture_count += 1

                elif session_type == "Lab":

                    lab_count += 1

                else:

                    raise SolverInputError(
                        f"Invalid session type: {session_id}"
                    )

                prepared_session = deepcopy(session)

                prepared_session["credits"] = int(credits)

                prepared_session["is_mandatory"] = is_mandatory

                prepared_session["match_percentage"] = (
                    course.get("match_percentage")
                )

                prepared_sessions.append(prepared_session)

            # Preserve complete lecture and lab combinations.

            has_lab = section["has_lab"]

            if has_lab not in (0, 1):

                raise SolverInputError(
                    f"Invalid lab metadata: {section_id}"
                )

            if lecture_count != 1 or lab_count != int(has_lab):

                raise SolverInputError(
                    f"Incomplete section sessions: {section_id}"
                )

            prepared_sessions.sort(
                key=lambda session: (
                    DAY_TO_IDX[session["day_of_week"]],
                    session["period"],
                    session["session_type"],
                )
            )

            # Copy section metadata without duplicating sessions.

            metadata = deepcopy({
                key: value
                for key, value in section.items()
                if key != "sessions"
            })

            metadata["credits"] = int(credits)

            metadata["is_mandatory"] = is_mandatory

            metadata["match_percentage"] = (
                course.get("match_percentage")
            )

            sec_meta[section_id] = metadata

            sec_rows_by_id[section_id] = prepared_sessions

    return PersonalSolverInput(
        mode=mode,
        student_id=student_id,
        timetable_id=timetable_id,
        home_group=home_group,
        preferences=request.preferences,
        mandatory_course_ids=mandatory_course_ids,
        course_credits=course_credits,
        course_scores=course_scores,
        sec_rows_by_id=sec_rows_by_id,
        sec_meta=sec_meta,
    )

# --------------------------------------------------
# Preference-based section filtering
# --------------------------------------------------

def filter_solver_sections(
    solver_input: PersonalSolverInput,
) -> dict[str, Any]:
    """
    Apply hard student scheduling restrictions.

    Preserve the original academic candidate pool.
    Do not silently relax student preferences.
    """

    preferences = solver_input.preferences

    excluded_ids = set(
        preferences.excluded_section_ids
    )

    eligible_section_ids = []

    excluded_section_ids = []

    group_restricted_section_ids = []

    sections_by_course = {
        course_id: []
        for course_id in sorted(
            solver_input.course_credits
        )
    }

    # Apply hard section restrictions.

    for section_id, metadata in sorted(
        solver_input.sec_meta.items()
    ):

        if section_id in excluded_ids:

            excluded_section_ids.append(section_id)

            continue

        if (
            not preferences.allow_group_mixing
            and metadata["group_number"]
            != solver_input.home_group
        ):

            group_restricted_section_ids.append(
                section_id
            )

            continue

        eligible_section_ids.append(section_id)

        course_id = metadata["course_id"]

        sections_by_course[course_id].append(
            section_id
        )

    # Identify courses without eligible sections.

    missing_mandatory_courses = sorted(
        course_id
        for course_id in solver_input.mandatory_course_ids
        if not sections_by_course[course_id]
    )

    unavailable_optional_courses = sorted(
        course_id
        for course_id, section_ids
        in sections_by_course.items()
        if (
            course_id
            not in solver_input.mandatory_course_ids
            and not section_ids
        )
    )

    schedulable_course_ids = sorted(
        course_id
        for course_id, section_ids
        in sections_by_course.items()
        if section_ids
    )

    unmatched_excluded_section_ids = sorted(
        excluded_ids - set(solver_input.sec_meta)
    )

    # Determine whether optimization can proceed.

    blocking_reasons = []

    if not solver_input.course_credits:

        blocking_reasons.append(
            "NO_COURSES"
        )

    elif not eligible_section_ids:

        blocking_reasons.append(
            "NO_ELIGIBLE_SECTIONS"
        )

    if missing_mandatory_courses:

        blocking_reasons.append(
            "MISSING_MANDATORY_COURSES"
        )

    return {
        "eligible_section_ids":
            eligible_section_ids,

        "excluded_section_ids":
            excluded_section_ids,

        "group_restricted_section_ids":
            group_restricted_section_ids,

        "unmatched_excluded_section_ids":
            unmatched_excluded_section_ids,

        "sections_by_course":
            sections_by_course,

        "schedulable_course_ids":
            schedulable_course_ids,

        "missing_mandatory_courses":
            missing_mandatory_courses,

        "unavailable_optional_courses":
            unavailable_optional_courses,

        "original_section_count":
            len(solver_input.sec_meta),

        "eligible_section_count":
            len(eligible_section_ids),

        "schedulable_course_count":
            len(schedulable_course_ids),

        "schedulable_credits":
            sum(
                solver_input.course_credits[course_id]
                for course_id in schedulable_course_ids
            ),

        "blocking_reasons":
            blocking_reasons,

        "ready_for_optimization":
            not blocking_reasons,
    }

# --------------------------------------------------
# Core CP-SAT model construction
# --------------------------------------------------

def build_hard_constraint_model(
    solver_input: PersonalSolverInput,
) -> dict[str, Any]:
    """
    Construct the section-selection CP-SAT model.

    Adapted from the original personal timetable solver.

    This stage constructs hard constraints only.
    Preference objectives are added separately.
    """

    filtering = filter_solver_sections(
        solver_input
    )
    eligible_sids = filtering[
        "eligible_section_ids"
    ]

    # Defensive capacity validation before constructing
    # any section-selection decision variables.

    for section_id in eligible_sids:

        validate_section_capacity(
            solver_input.sec_meta[section_id],
            solver_input.sec_rows_by_id[section_id],
        )

    # Initialize the original section-based model.

    model = cp_model.CpModel()
    x = {
        section_id: model.NewBoolVar(
            f"x_{index}"
        )
        for index, section_id
        in enumerate(eligible_sids)
    }

    # Group eligible sections by academic course.

    by_course = filtering[
        "sections_by_course"
    ]

    # Group eligible sections by weekly time slot.

    by_slot = {
        (day_index, period_index): []
        for day_index in range(5)
        for period_index in range(4)
    }

    for section_id in eligible_sids:

        for session in solver_input.sec_rows_by_id[
            section_id
        ]:

            day_index = DAY_TO_IDX[
                session["day_of_week"]
            ]

            period_index = session["period"] - 1

            by_slot[
                (day_index, period_index)
            ].append(section_id)

    # --------------------------------------------------
    # Constraint 1: Academic course selection
    # --------------------------------------------------

    for course_id, section_ids in by_course.items():

        selected_sections = sum(
            x[section_id]
            for section_id in section_ids
        )

        if course_id in solver_input.mandatory_course_ids:

            # Every mandatory course must be selected.

            model.Add(selected_sections == 1)

        else:

            # Optional courses cannot be duplicated.

            model.Add(selected_sections <= 1)

    # --------------------------------------------------
    # Constraint 2: Zero time-slot overlaps
    # --------------------------------------------------

    occ = {}

    for day_index in range(5):

        for period_index in range(4):

            slot = (
                day_index,
                period_index,
            )

            section_ids = by_slot[slot]

            if section_ids:

                selected_sections = sum(
                    x[section_id]
                    for section_id in section_ids
                )

                model.Add(
                    selected_sections <= 1
                )

                occupancy = model.NewBoolVar(
                    f"occ_{day_index}_{period_index}"
                )

                model.Add(
                    occupancy == selected_sections
                )

                occ[slot] = occupancy

            else:

                occ[slot] = model.NewConstant(0)

    # --------------------------------------------------
    # Constraint 3: Academic credit preservation
    # --------------------------------------------------

    total_cred_expr = sum(
        solver_input.course_credits[
            solver_input.sec_meta[
                section_id
            ]["course_id"]
        ] * x[section_id]
        for section_id in eligible_sids
    )

    effective_target_credits = None

    min_credits = None

    max_credits = None

    cred_diff = None

    if solver_input.mode == "current_courses":

        mandatory_credits = sum(
            solver_input.course_credits[course_id]
            for course_id
            in solver_input.mandatory_course_ids
        )

        # Preserve every actual academic credit.

        min_credits = mandatory_credits

        max_credits = mandatory_credits

        model.Add(
            total_cred_expr == mandatory_credits
        )

    elif solver_input.mode == "recommended_courses":

        # Resolve the student's advisory credit target.

        effective_target_credits = (
            solver_input.preferences.target_credits
            if solver_input.preferences.target_credits
            is not None
            else DEFAULT_TARGET_CREDITS
        )

        # Count available credits once per course.

        pool_credits = filtering[
            "schedulable_credits"
        ]

        min_credits = 1

        max_credits = min(
            MAX_PLANNING_CREDITS,
            pool_credits,
        )

        # Enforce a nonempty recommended timetable.

        model.Add(
            sum(x.values()) >= 1
        )

        model.Add(
            total_cred_expr >= min_credits
        )

        model.Add(
            total_cred_expr <= max_credits
        )

        # Exact absolute deviation from the target.

        cred_diff = model.NewIntVar(
            0,
            MAX_PLANNING_CREDITS,
            "cred_diff",
        )

        model.AddAbsEquality(
            cred_diff,
            total_cred_expr - effective_target_credits,
        )

    else:

        raise SolverInputError(
            "Unsupported optimization mode."
        )

    # --------------------------------------------------
    # Constraint 4: Block unavailable candidate pools
    # --------------------------------------------------

    if not filtering["ready_for_optimization"]:

        # Explicitly mark the model as infeasible.
        # Never remove mandatory requirements.

        model.Add(False)

    return {
        "model": model,
        "x": x,
        "occ": occ,
        "by_course": by_course,
        "by_slot": by_slot,
        "eligible_section_ids": eligible_sids,
               "total_cred_expr": total_cred_expr,

        "effective_target_credits":
            effective_target_credits,

        "min_credits": min_credits,

        "max_credits": max_credits,

        "cred_diff": cred_diff,

        "filtering": filtering,
    }


# --------------------------------------------------
# Defensive section and classroom capacity validation
# --------------------------------------------------

def validate_section_capacity(
    metadata: dict[str, Any],
    sessions: list[dict[str, Any]],
) -> None:
    """
    Validate section and physical classroom capacity.

    Existing student participation must not be
    counted twice.

    Capacity information represents the candidate
    pool's database snapshot.
    """

    section_id = metadata.get(
        "section_id",
        "UNKNOWN",
    )

    max_capacity = metadata.get("max_capacity")

    enrolled_count = metadata.get("enrolled_count")

    is_current_section = metadata.get(
        "is_current_section"
    )

    # Validate section capacity metadata.

    if (
        type(max_capacity) is not int
        or max_capacity <= 0
        or type(enrolled_count) is not int
        or enrolled_count < 0
        or type(is_current_section) is not bool
    ):

        raise SolverInputError(
            f"Invalid section capacity metadata: {section_id}"
        )

    # Existing registrations do not consume
    # an additional section seat.

    additional_section_seats = (
        0 if is_current_section else 1
    )

    if (
        enrolled_count + additional_section_seats
        > max_capacity
    ):

        raise SolverInputError(
            f"Section capacity exceeded: {section_id}"
        )

    if not sessions:

        raise SolverInputError(
            f"Missing sessions for section: {section_id}"
        )

    # Validate every lecture and lab classroom.

    for session in sessions:

        session_id = session.get(
            "session_id",
            "UNKNOWN",
        )

        room_capacity = session.get(
            "room_capacity"
        )

        occupied_seats = session.get(
            "room_occupied_seats"
        )

        already_in_activity = session.get(
            "student_already_in_activity"
        )

        if (
            type(room_capacity) is not int
            or room_capacity <= 0
            or type(occupied_seats) is not int
            or occupied_seats < 0
            or type(already_in_activity) is not bool
        ):

            raise SolverInputError(
                f"Invalid classroom capacity metadata: {session_id}"
            )

        # Shared lectures may already include the
        # student through another section.

        additional_room_seats = (
            0 if already_in_activity else 1
        )

        if (
            occupied_seats + additional_room_seats
            > room_capacity
        ):

            raise SolverInputError(
                f"Classroom capacity exceeded: {session_id}"
            )
            # ============================================================
# MULTI-CRITERIA PREFERENCE OPTIMIZATION
# Adapted from the original personal timetable solver.
# ============================================================

_PERIOD_WEIGHTS = {
    "Morning": {
        1: 36, 2: 28, 3: -18, 4: -42,
    },
    "Afternoon": {
        1: -18, 2: 28, 3: 36, 4: -22,
    },
    "Evening": {
        1: -42, 2: -18, 3: 28, 4: 38,
    },
    "Any": {
        1: 0, 2: 0, 3: 0, 4: 0,
    },
}


_DENSITY_WEIGHTS = {
    "compact": {
        "active_days": -130,
        "gaps": -45,
        "overload": -25,
    },
    "balanced": {
        "active_days": -20,
        "gaps": -70,
        "overload": -100,
    },
    "spread": {
        "active_days": 110,
        "gaps": -25,
        "overload": -160,
    },
}


def add_preference_objective(
    solver_input: PersonalSolverInput,
    context: dict[str, Any],
) -> dict[str, Any]:
    """
    Add the original multi-criteria preference objective
    to the validated hard constraint model.
    """

    model = context["model"]

    x = context["x"]

    occ = context["occ"]

    preferences = solver_input.preferences

    active_day = {}

    gap_vars = []

    overload_vars = []

    objective_terms = []

    section_coefficients = {}

    # --------------------------------------------------------
    # 1. Daily activity, gap and overload variables
    # --------------------------------------------------------

    for day_index in range(len(DAY_ORDER)):

        periods = [
            occ[(day_index, period_index)]
            for period_index in range(4)
        ]

        day_sum = sum(periods)

        active = model.NewBoolVar(
            f"active_day_{day_index}"
        )

        for occupancy in periods:

            model.Add(occupancy <= active)

        model.Add(active <= day_sum)

        active_day[day_index] = active

        # P1 and P3 occupied, P2 empty.

        gap_1 = model.NewBoolVar(
            f"gap_1_{day_index}"
        )

        model.AddMinEquality(
            gap_1,
            [
                periods[0],
                periods[2],
                1 - periods[1],
            ],
        )

        # P2 and P4 occupied, P3 empty.

        gap_2 = model.NewBoolVar(
            f"gap_2_{day_index}"
        )

        model.AddMinEquality(
            gap_2,
            [
                periods[1],
                periods[3],
                1 - periods[2],
            ],
        )

        # P1 and P4 occupied, P2 and P3 empty.

        gap_3 = model.NewBoolVar(
            f"gap_3_{day_index}"
        )

        model.AddMinEquality(
            gap_3,
            [
                periods[0],
                periods[3],
                1 - periods[1],
                1 - periods[2],
            ],
        )

        gap_vars.extend([
            gap_1,
            gap_2,
            gap_3,
        ])

        # Four occupied periods indicate an overloaded day.

        overload = model.NewBoolVar(
            f"overload_{day_index}"
        )

        model.AddMinEquality(
            overload,
            periods,
        )

        overload_vars.append(overload)

    # --------------------------------------------------------
    # 2. Section preference coefficients
    # --------------------------------------------------------

    period_weights = _PERIOD_WEIGHTS[
        preferences.preferred_period
    ]

    for section_id in context["eligible_section_ids"]:

        metadata = solver_input.sec_meta[
            section_id
        ]

        sessions = solver_input.sec_rows_by_id[
            section_id
        ]

        course_id = metadata["course_id"]

        # Only recommended courses have recommendation scores.

        if solver_input.mode == "recommended_courses":

            recommendation_score = (
                solver_input.course_scores[course_id]
            )

        else:

            recommendation_score = 0

        fill_penalty = round(
            (
                metadata["enrolled_count"]
                / metadata["max_capacity"]
            ) * 10
        )

        home_bonus = (
            8
            if metadata["group_number"]
            == solver_input.home_group
            else 0
        )

        period_bonus = sum(
            period_weights[session["period"]]
            for session in sessions
        )

        coefficient = (
            recommendation_score * 10
            + period_bonus
            + home_bonus
            - fill_penalty
        )

        section_coefficients[section_id] = coefficient

        objective_terms.append(
            coefficient * x[section_id]
        )

    # --------------------------------------------------------
    # 3. Recommended credit target deviation
    # --------------------------------------------------------

    if context["cred_diff"] is not None:

        objective_terms.append(
            -28 * context["cred_diff"]
        )

    # --------------------------------------------------------
    # 4. Preferred days off
    # --------------------------------------------------------

    preferred_days_off = set(
        preferences.preferred_days_off
    )

    for day_index, day_name in enumerate(DAY_ORDER):

        if day_name in preferred_days_off:

            objective_terms.append(
                -240 * active_day[day_index]
            )

    # --------------------------------------------------------
    # 5. Schedule density preferences
    # --------------------------------------------------------

    density_weights = _DENSITY_WEIGHTS[
        preferences.density
    ]

    objective_terms.append(
        density_weights["active_days"]
        * sum(active_day.values())
    )

    objective_terms.append(
        density_weights["gaps"]
        * sum(gap_vars)
    )

    objective_terms.append(
        density_weights["overload"]
        * sum(overload_vars)
    )

    # --------------------------------------------------------
    # 6. Maximize the original weighted objective
    # --------------------------------------------------------

    objective_expr = sum(objective_terms)

    model.Maximize(objective_expr)

    context.update({
        "active_day": active_day,
        "gap_vars": gap_vars,
        "overload_vars": overload_vars,
        "section_coefficients": section_coefficients,
        "objective_expr": objective_expr,
    })

    return context


# ============================================================
# GENERATE MULTIPLE DISTINCT TIMETABLE OPTIONS
# ============================================================


def solve_personal_options(
    solver_input: PersonalSolverInput,
    max_options: int = MAX_OPTIONS,
    time_limit_s: float = DEFAULT_TIME_LIMIT_SECONDS,
) -> dict[str, Any]:
    """
    Generate up to three distinct timetable options.

    Hard constraints are never automatically relaxed.
    """

    from copy import deepcopy
    from math import isfinite
    from time import perf_counter

    if (
        type(max_options) is not int
        or not 1 <= max_options <= MAX_OPTIONS
    ):

        raise SolverInputError(
            "Maximum options must be between 1 and 3."
        )

    if (
        type(time_limit_s) not in (int, float)
        or not isfinite(time_limit_s)
        or time_limit_s <= 0
    ):

        raise SolverInputError(
            "Solver time limit must be positive and finite."
        )

    started_at = perf_counter()

    context = build_hard_constraint_model(
        solver_input
    )

    filtering = context["filtering"]

    diagnostics = {
        "requested_options": max_options,
        "generated_options": 0,
        "attempt_count": 0,
        "attempt_statuses": [],
        "attempt_wall_times_ms": [],
        "time_limit_per_attempt_seconds": time_limit_s,
        "wall_time_ms": 0,
        "relaxed_constraints": [],
        "blocking_reasons": list(
            filtering["blocking_reasons"]
        ),
        "eligible_section_count": (
            filtering["eligible_section_count"]
        ),
        "schedulable_course_count": (
            filtering["schedulable_course_count"]
        ),
        "effective_target_credits": (
            context["effective_target_credits"]
        ),
        "termination_reason": None,
    }

    if not filtering["ready_for_optimization"]:

        diagnostics["termination_reason"] = (
            "CANDIDATE_POOL_BLOCKED"
        )

        diagnostics["wall_time_ms"] = round(
            (perf_counter() - started_at) * 1000
        )

        return {
            "solver_status": "INFEASIBLE",
            "options": [],
            "diagnostics": diagnostics,
        }

    context = add_preference_objective(
        solver_input,
        context,
    )

    model = context["model"]

    x = context["x"]

    eligible_sids = context["eligible_section_ids"]

    validation_error = model.Validate()

    if validation_error:

        raise SolverInputError(
            f"Invalid CP-SAT model: {validation_error}"
        )

    options = []

    first_status = None

    # --------------------------------------------------------
    # Solve repeatedly using the original no-good cuts.
    # --------------------------------------------------------

    for option_index in range(max_options):

        solver = cp_model.CpSolver()

        solver.parameters.num_search_workers = 1

        solver.parameters.max_time_in_seconds = float(
            time_limit_s
        )

        solver.parameters.random_seed = (
            42 + option_index
        )

        status = solver.Solve(model)

        status_name = solver.StatusName(status)

        diagnostics["attempt_count"] += 1

        diagnostics["attempt_statuses"].append(
            status_name
        )

        diagnostics["attempt_wall_times_ms"].append(
            round(solver.WallTime() * 1000)
        )

        if first_status is None:

            first_status = status_name

        if status == cp_model.MODEL_INVALID:

            raise SolverInputError(
                "CP-SAT rejected the optimization model."
            )

        if status == cp_model.INFEASIBLE:

            diagnostics["termination_reason"] = (
                "NO_FEASIBLE_TIMETABLE"
                if not options
                else "NO_MORE_DISTINCT_OPTIONS"
            )

            break

        if status == cp_model.UNKNOWN:

            diagnostics["termination_reason"] = (
                "SEARCH_LIMIT_REACHED"
            )

            break

        if status not in (
            cp_model.OPTIMAL,
            cp_model.FEASIBLE,
        ):

            raise SolverInputError(
                f"Unexpected solver status: {status_name}"
            )

        chosen = sorted(
            section_id
            for section_id in eligible_sids
            if solver.Value(x[section_id]) == 1
        )

        if not chosen:

            raise SolverInputError(
                "Solver returned an empty timetable."
            )

        selected_course_ids = sorted({
            solver_input.sec_meta[section_id]["course_id"]
            for section_id in chosen
        })

        sessions = []

        for section_id in chosen:

            sessions.extend(
                deepcopy(
                    solver_input.sec_rows_by_id[section_id]
                )
            )

        sessions.sort(
            key=lambda session: (
                DAY_TO_IDX[session["day_of_week"]],
                session["period"],
                session["course_id"],
                session["session_type"],
            )
        )

        total_credits = solver.Value(
            context["total_cred_expr"]
        )

        credit_deviation = (
            solver.Value(context["cred_diff"])
            if context["cred_diff"] is not None
            else None
        )

        option = {
            "option_id": f"OPTION-{option_index + 1}",
            "rank": option_index + 1,
            "solver_status": status_name,
            "is_optimal": status == cp_model.OPTIMAL,
            "objective_score": solver.ObjectiveValue(),
            "best_objective_bound": (
                solver.BestObjectiveBound()
            ),
            "selected_section_ids": chosen,
            "selected_course_ids": selected_course_ids,
            "total_credits": total_credits,
            "credit_deviation": credit_deviation,
            "active_days": sum(
                solver.Value(variable)
                for variable
                in context["active_day"].values()
            ),
            "gap_pattern_count": sum(
                solver.Value(variable)
                for variable in context["gap_vars"]
            ),
            "overloaded_days": sum(
                solver.Value(variable)
                for variable
                in context["overload_vars"]
            ),
            "sessions": sessions,
        }

        options.append(option)

        # Avoid another solve if the requested count is reached.

        if len(options) == max_options:

            diagnostics["termination_reason"] = (
                "REQUESTED_OPTIONS_REACHED"
            )

            break

        # Original symmetric Hamming-distance constraint:
        # The next option must differ in at least two
        # section-selection decisions.

        chosen_set = set(chosen)

        model.Add(
            sum(
                1 - x[section_id]
                for section_id in chosen
            )
            + sum(
                x[section_id]
                for section_id in eligible_sids
                if section_id not in chosen_set
            )
            >= 2
        )

    # A time-limited feasible solution is not necessarily
    # globally optimal. Order returned options by actual score.

    options.sort(
        key=lambda option: (
            -option["objective_score"],
            tuple(option["selected_section_ids"]),
        )
    )

    for rank, option in enumerate(options, start=1):

        option["rank"] = rank

        option["option_id"] = f"OPTION-{rank}"

    diagnostics["generated_options"] = len(options)

    diagnostics["wall_time_ms"] = round(
        (perf_counter() - started_at) * 1000
    )

    return {
        "solver_status": first_status or "UNKNOWN",
        "options": options,
        "diagnostics": diagnostics,
    }


# ============================================================
# PERSONAL OPTIMIZATION ORCHESTRATION
# ============================================================


def optimize_personal_schedule(
    student_id: str,
    mode: OptimizationMode = "current_courses",
    preferences: PreferenceProfile | None = None,
    max_options: int = MAX_OPTIONS,
    time_limit_s: float = DEFAULT_TIME_LIMIT_SECONDS,
) -> dict[str, Any]:
    """
    Build an actual PostgreSQL candidate pool and generate
    personalized timetable options.

    This function is strictly advisory and read-only.
    """

    from copy import deepcopy
    from time import perf_counter

    from .schemas import PersonalOptimizationRequest

    from .repository import read_only_connection

    from .recommender_adapter import (
        build_current_course_candidates,
        build_recommended_course_candidates,
    )

    started_at = perf_counter()

    if (
        not isinstance(student_id, str)
        or not student_id.strip()
    ):

        raise SolverInputError(
            "Student ID is required."
        )

    if preferences is None:

        preferences = PreferenceProfile()

    request = PersonalOptimizationRequest.model_validate({
        "mode": mode,
        "preferences": preferences.model_dump(),
    })

    # Load all candidates from one consistent
    # read-only PostgreSQL transaction.

    with read_only_connection() as connection:

        if request.mode == "current_courses":

            candidate_pool = (
                build_current_course_candidates(
                    connection,
                    student_id,
                )
            )

        else:

            candidate_pool = (
                build_recommended_course_candidates(
                    connection,
                    student_id,
                )
            )

        solver_input = prepare_solver_input(
            candidate_pool,
            request.preferences,
        )

    # The database connection has been closed.
    # Optimization now runs entirely in memory.

        result = solve_personal_options(
        solver_input,
        max_options=max_options,
        time_limit_s=time_limit_s,
    )

    # Independently validate and enrich every generated option.

    from .metrics_validator import enrich_schedule_option

    result["options"] = [
        enrich_schedule_option(
            solver_input,
            option,
        )
        for option in result["options"]
    ]

    result["diagnostics"]["total_wall_time_ms"] = round(
        (perf_counter() - started_at) * 1000
    )
    return {
        "success": bool(result["options"]),
        "student_id": solver_input.student_id,
        "timetable_id": solver_input.timetable_id,
        "mode": solver_input.mode,
        "preferences": request.preferences.model_dump(),
        "profile": deepcopy(candidate_pool["profile"]),
        "timetable": deepcopy(candidate_pool["timetable"]),
        "candidate_summary": deepcopy(
            candidate_pool["summary"]
        ),
        "warnings": deepcopy(
            candidate_pool.get("warnings", [])
        ),
        "discrepancies": deepcopy(
            candidate_pool.get("discrepancies")
        ),
        "solver_status": result["solver_status"],
        "options": result["options"],
        "diagnostics": result["diagnostics"],
        "advisory_only": True,
        "notice": (
            "Generated timetable options are advisory. "
            "No academic enrollments or timetable "
            "registrations have been changed. "
            "Availability is based on the database snapshot "
            "used during optimization."
        ),
    }