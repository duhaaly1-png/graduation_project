from collections import defaultdict
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from ortools.sat.python import cp_model

from database import (
    NotFoundError,
    execute_one,
    execute_query,
    get_student_preferred_study_period,
    gpa_credit_cap,
)
from recommendations.recommender import SISCourseRecommender
from schemas import (
    OptimizationBadge,
    PreferenceProfile,
    ScheduleMetrics,
    SolverDiagnostics,
)
from timetable_solver.metrics_validator import DAY_ORDER, DAY_TO_IDX, compute_schedule_metrics

_PERIOD_WEIGHTS: Dict[str, Dict[int, int]] = {
    "Morning": {1: 36, 2: 28, 3: -18, 4: -42},
    "Afternoon": {1: -18, 2: 28, 3: 36, 4: -22},
    "Evening": {1: -42, 2: -18, 3: 28, 4: 38},
    "Any": {1: 0, 2: 0, 3: 0, 4: 0},
}


def _build_badges(
    metrics: ScheduleMetrics,
    prefs: PreferenceProfile,
    relaxed: List[str],
) -> List[OptimizationBadge]:
    gap_text = (
        "Zero idle campus gaps between classes"
        if metrics.total_gap_minutes == 0
        else f"Total weekly campus gaps: {metrics.total_gap_minutes} mins"
    )
    badges = [
        OptimizationBadge(
            icon="zap",
            title="Gap Optimization",
            text=gap_text,
            color="emerald" if metrics.total_gap_minutes <= 60 else "amber",
        ),
        OptimizationBadge(
            icon="scale",
            title="Workload Balance",
            text=f"{metrics.active_days} study day(s) • max {metrics.max_daily_hours}h/day ({metrics.total_credits} cr)",
            color="blue" if metrics.max_daily_hours <= 6 else "amber",
        ),
        OptimizationBadge(
            icon="target",
            title="Preference & Track Fit",
            text=f"{metrics.preference_match_pct:.0f}% {prefs.preferred_period} match • {metrics.syllabus_fit_pct:.0f}% curriculum fit",
            color="purple",
        ),
        OptimizationBadge(
            icon="shield",
            title="Conflict-Free Verified",
            text=(
                "100% clash-free across all lectures & labs"
                if not relaxed
                else f"Clash-free (relaxed: {', '.join(relaxed)})"
            ),
            color="emerald",
        ),
    ]
    return badges


def _build_option_label(index: int, metrics: ScheduleMetrics, prefs: PreferenceProfile) -> Tuple[str, str, str]:
    if index == 0:
        return (
            f"Top AI Match ({prefs.preferred_period} • {prefs.density.title()})",
            f"Highest CP-SAT objective across {metrics.active_days} days with {metrics.preference_match_pct:.0f}% period alignment.",
            "primary",
        )
    if index == 1:
        return (
            f"Alternative Layout ({metrics.active_days}-Day Schedule)",
            f"Distinct section mix ({metrics.total_credits} cr, {metrics.total_gap_minutes} min gaps) balancing core & elective slots.",
            "secondary",
        )
    return (
        f"Flexible Option ({metrics.max_daily_hours}h Max Daily Load)",
        f"Alternative clash-free combination ({metrics.total_courses if hasattr(metrics, 'total_courses') else metrics.unique_courses} courses, {metrics.active_days} active days).",
        "tertiary",
    )


def _solve_personal_cpsat(
    sec_rows_by_id: Dict[str, List[Dict[str, Any]]],
    sec_meta: Dict[str, Dict[str, Any]],
    course_scores: Dict[str, int],
    course_credits: Dict[str, int],
    prefs: PreferenceProfile,
    credit_cap: int,
    home_group: int,
    allow_mixing: bool,
    min_credit_floor: int,
    max_options: int = 3,
    time_limit_s: float = 0.5,
) -> Tuple[List[List[str]], str]:
    """Run single-worker Micro-CP-SAT and return up to max_options distinct clash-free section-ID lists."""
    eligible_sids = [
        sid
        for sid, meta in sorted(sec_meta.items())
        if allow_mixing or int(meta["group_number"]) == home_group
    ]
    if not eligible_sids:
        return [], "INFEASIBLE"

    by_course: Dict[str, List[str]] = defaultdict(list)
    by_slot: Dict[Tuple[int, int], List[str]] = defaultdict(list)

    for sid in eligible_sids:
        cid = str(sec_meta[sid]["course_id"])
        by_course[cid].append(sid)
        for sess in sec_rows_by_id[sid]:
            d_idx = DAY_TO_IDX.get(str(sess["day_of_week"]), -1)
            p_idx = int(sess["period"]) - 1
            if 0 <= d_idx < 5 and 0 <= p_idx < 4:
                by_slot[(d_idx, p_idx)].append(sid)

    pool_credits = sum(course_credits[cid] for cid in by_course)
    eff_target = min(int(prefs.target_credits or min(18, credit_cap)), credit_cap)
    max_c = min(credit_cap, eff_target + 2)
    min_c = min(max(min_credit_floor, eff_target - 3), max_c, pool_credits)
    if min_c <= 0 or max_c <= 0:
        return [], "INFEASIBLE"

    model = cp_model.CpModel()
    x: Dict[str, cp_model.IntVar] = {sid: model.NewBoolVar(f"x_{i}") for i, sid in enumerate(eligible_sids)}

    # 1. At most 1 section per course
    for cid, sids in by_course.items():
        if len(sids) > 1:
            model.Add(sum(x[s] for s in sids) <= 1)

    # 2. Zero slot overlaps + occupancy variables per (day, period)
    occ: Dict[Tuple[int, int], cp_model.IntVar] = {}
    for d in range(5):
        for p in range(4):
            sids = by_slot.get((d, p), [])
            if sids:
                model.Add(sum(x[s] for s in sids) <= 1)
                o = model.NewBoolVar(f"occ_{d}_{p}")
                model.Add(o == sum(x[s] for s in sids))
                occ[(d, p)] = o
            else:
                occ[(d, p)] = model.NewConstant(0)

    # 3. Safe clamped credit bounds
    total_cred_expr = sum(course_credits[str(sec_meta[sid]["course_id"])] * x[sid] for sid in eligible_sids)
    model.Add(total_cred_expr >= min_c)
    model.Add(total_cred_expr <= max_c)

    # Credit closeness to eff_target
    cred_diff = model.NewIntVar(0, credit_cap, "cred_diff")
    model.Add(cred_diff >= total_cred_expr - eff_target)
    model.Add(cred_diff >= eff_target - total_cred_expr)

    # 4. Daily active, gap, and overload linear variables
    active_day: Dict[int, cp_model.IntVar] = {}
    gap_vars: List[cp_model.IntVar] = []
    overload_vars: List[cp_model.IntVar] = []

    for d in range(5):
        ad = model.NewBoolVar(f"ad_{d}")
        day_sum = sum(occ[(d, p)] for p in range(4))
        for p in range(4):
            model.Add(occ[(d, p)] <= ad)
        model.Add(ad <= day_sum)
        active_day[d] = ad

        # Gaps: P1 & P3 without P2; P2 & P4 without P3; P1 & P4 without P2 & P3
        g1 = model.NewBoolVar(f"g1_{d}")
        model.Add(g1 >= occ[(d, 0)] + occ[(d, 2)] - occ[(d, 1)] - 1)
        g2 = model.NewBoolVar(f"g2_{d}")
        model.Add(g2 >= occ[(d, 1)] + occ[(d, 3)] - occ[(d, 2)] - 1)
        g3 = model.NewBoolVar(f"g3_{d}")
        model.Add(g3 >= occ[(d, 0)] + occ[(d, 3)] - occ[(d, 1)] - occ[(d, 2)] - 1)
        gap_vars.extend([g1, g2, g3])

        ov = model.NewBoolVar(f"ov_{d}")
        model.Add(ov >= day_sum - 3)
        overload_vars.append(ov)

    # 5. Multi-criteria objective
    obj_terms = []

    # Recommender curriculum priority & light congestion / home-group tie-breakers
    p_weights = _PERIOD_WEIGHTS.get(prefs.preferred_period, _PERIOD_WEIGHTS["Any"])
    for sid in eligible_sids:
        meta = sec_meta[sid]
        cid = str(meta["course_id"])
        rec_score = int(course_scores.get(cid, 70))
        fill_penalty = round((int(meta["enrolled_count"]) / max(1, int(meta["max_capacity"]))) * 10)
        home_bonus = 8 if int(meta["group_number"]) == home_group else 0
        period_bonus = sum(p_weights.get(int(sess["period"]), 0) for sess in sec_rows_by_id[sid])
        coeff = rec_score * 10 + period_bonus + home_bonus - fill_penalty
        obj_terms.append(coeff * x[sid])

    obj_terms.append(-28 * cred_diff)

    # Days off penalty
    days_off_set = {d.strip().lower() for d in prefs.preferred_days_off}
    for d_idx, day_name in enumerate(DAY_ORDER):
        if day_name.lower() in days_off_set or day_name[:3].lower() in days_off_set:
            obj_terms.append(-240 * active_day[d_idx])

    # Density objective weights
    if prefs.density == "compact":
        obj_terms.append(-130 * sum(active_day.values()))
        obj_terms.append(-45 * sum(gap_vars))
        obj_terms.append(-25 * sum(overload_vars))
    elif prefs.density == "spread":
        obj_terms.append(110 * sum(active_day.values()))
        obj_terms.append(-160 * sum(overload_vars))
        obj_terms.append(-25 * sum(gap_vars))
    else:  # balanced
        obj_terms.append(-20 * sum(active_day.values()))
        obj_terms.append(-70 * sum(gap_vars))
        obj_terms.append(-100 * sum(overload_vars))

    model.Maximize(sum(obj_terms))

    solutions: List[List[str]] = []
    last_status = "INFEASIBLE"

    for opt_idx in range(max_options):
        solver = cp_model.CpSolver()
        solver.parameters.num_search_workers = 1
        solver.parameters.max_time_in_seconds = float(time_limit_s)
        solver.parameters.random_seed = 42 + opt_idx

        status = solver.Solve(model)
        if opt_idx == 0:
            last_status = solver.StatusName(status)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            break

        chosen = sorted(sid for sid in eligible_sids if solver.Value(x[sid]) == 1)
        if not chosen:
            break
        solutions.append(chosen)

        # Symmetric Hamming no-good cut (at least 2 bits differ so next option is meaningfully distinct)
        chosen_set = set(chosen)
        model.Add(
            sum(1 - x[s] for s in chosen) + sum(x[s] for s in eligible_sids if s not in chosen_set) >= 2
        )

    return solutions, last_status


def optimize_personal_schedule(
    student_id: str,
    preferences: Optional[PreferenceProfile] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Online single-worker Micro-CP-SAT personalized timetable optimizer.
    Combines dataset defaults (preferred_study_period, gpa credit cap) with live UI overrides,
    returns 1-3 distinct clash-free schedule options with verified computed metrics & badges.
    """
    t0 = time.perf_counter()

    student = execute_one(
        """
        SELECT s.*, d.department_name
        FROM students s
        JOIN departments d ON s.department_id = d.department_id
        WHERE s.student_id = ?
        """,
        (student_id,),
        db_path=db_path,
    )
    if not student:
        raise NotFoundError(f"Student '{student_id}' not found.")

    student_dept = str(student["department_id"])
    student_gpa = float(student["gpa"] or 0.0)
    home_group = int(student.get("home_group_number") or 1)
    cap = gpa_credit_cap(student_gpa)
    dataset_period = get_student_preferred_study_period(student_id, db_path=db_path)
    default_target_credits = min(18, cap)

    dataset_defaults = {
        "preferred_study_period": dataset_period,
        "gpa": round(student_gpa, 2),
        "gpa_credit_cap": cap,
        "target_credits": default_target_credits,
        "home_group_number": home_group,
        "home_lab_subgroup": str(student.get("home_lab_subgroup") or "A"),
    }

    if preferences is None:
        eff_prefs = PreferenceProfile(
            preferred_period=dataset_period,
            preferred_days_off=[],
            density="balanced",
            target_credits=default_target_credits,
            allow_group_mixing=True,
            excluded_section_ids=[],
        )
    else:
        eff_prefs = preferences.model_copy(
            update={
                "target_credits": min(preferences.target_credits or default_target_credits, cap),
            }
        )

    # Current active registrations
    cur_reg_rows = execute_query(
        """
        SELECT cr.section_id, cs.course_id
        FROM course_registrations cr
        JOIN course_sections cs ON cr.section_id = cs.section_id
        WHERE cr.student_id = ? AND cr.status = 'Registered'
        ORDER BY cr.section_id
        """,
        (student_id,),
        db_path=db_path,
    )
    current_section_ids = [str(r["section_id"]) for r in cur_reg_rows]
    current_course_ids = sorted({str(r["course_id"]) for r in cur_reg_rows})
    current_section_set = set(current_section_ids)

    # Top-14 candidate courses from upgraded recommender (including currently enrolled)
    recommender = SISCourseRecommender()
    rec_result = recommender.recommend(
        student_id,
        top_n=14,
        include_current_enrolled=True,
        db_path=db_path,
    )
    rec_items = rec_result["top_recommendations"]
    course_scores = {c["course_id"]: int(c["score"]) for c in rec_items}
    course_match_map = {c["course_id"]: int(c["match_percentage"]) for c in rec_items}
    course_credits = {c["course_id"]: int(c["credits"]) for c in rec_items}
    candidate_cids = list(course_scores.keys())

    # Active published timetable
    pub = execute_one(
        "SELECT timetable_id FROM published_timetables WHERE status = 'Published' ORDER BY published_at DESC LIMIT 1",
        db_path=db_path,
    )
    timetable_id = pub["timetable_id"] if pub else "TT-2026-FALL"

    excluded_set = set(eff_prefs.excluded_section_ids or [])

    def _fetch_sessions_for_courses(cids: List[str], include_full_non_held: bool = False) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, Dict[str, Any]]]:
        if not cids:
            return {}, {}
        placeholders = ",".join(["?"] * len(cids))
        rows = execute_query(
            f"""
            SELECT ts.session_id, ts.section_id, ts.session_type, ts.slot_id, ts.room_id,
                   COALESCE(ts.lecture_group_key, cs.lecture_group_key, ts.section_id) AS lecture_group_key,
                   cs.course_id, cs.group_number, cs.section_number, cs.lab_subgroup,
                   cs.enrolled_count, cs.max_capacity, COALESCE(cs.dept_scope, 'SHARED') AS dept_scope,
                   c.course_name, c.credits, c.year_level, c.department_id,
                   d.department_name,
                   COALESCE(pc.course_type, c.course_type, 'Core') AS course_type,
                   COALESCE(pc.is_required, c.is_required, 1) AS is_required,
                   COALESCE(pc.course_block_id, 'BLK-C1') AS course_block_id,
                   slot.day_of_week, slot.period, slot.start_time, slot.end_time,
                   r.room_number, r.building, r.capacity AS room_capacity,
                   COALESCE(ts.instructor_id, cs.instructor_id) AS instructor_id,
                   COALESCE(i.instructor_name, 'TBA') AS instructor_name
            FROM timetable_sessions ts
            JOIN course_sections cs ON ts.section_id = cs.section_id
            JOIN courses c ON cs.course_id = c.course_id
            JOIN departments d ON c.department_id = d.department_id
            LEFT JOIN program_courses pc
              ON c.course_id = pc.course_id AND pc.department_id = ? AND pc.year_level = c.year_level
            JOIN time_slots slot ON ts.slot_id = slot.slot_id
            JOIN classrooms r ON ts.room_id = r.room_id
            LEFT JOIN instructors i ON COALESCE(ts.instructor_id, cs.instructor_id) = i.instructor_id
            WHERE ts.timetable_id = ?
              AND cs.course_id IN ({placeholders})
              AND (cs.dept_scope = 'SHARED' OR cs.dept_scope = ?)
            ORDER BY ts.section_id, slot.period
            """,
            (student_dept, timetable_id, *cids, student_dept),
            db_path=db_path,
        )

        by_sec: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        meta: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            sid = str(r["section_id"])
            if sid in excluded_set:
                continue
            is_held = sid in current_section_set
            if not include_full_non_held and not is_held and int(r["enrolled_count"]) >= int(r["max_capacity"]):
                continue
            dto_row = dict(r)
            dto_row["is_required"] = bool(dto_row["is_required"])
            dto_row["course_type"] = "Core" if dto_row["course_type"] == "Core" else "Elective"
            dto_row["match_percentage"] = course_match_map.get(str(r["course_id"]), 80)
            by_sec[sid].append(dto_row)
            if sid not in meta:
                meta[sid] = dto_row
        return by_sec, meta

    sec_rows_by_id, sec_meta = _fetch_sessions_for_courses(candidate_cids)

    # Deterministic solve with graceful relaxation ladder (never HTTP 500)
    relaxed_constraints: List[str] = []
    solutions, solver_status = _solve_personal_cpsat(
        sec_rows_by_id=sec_rows_by_id,
        sec_meta=sec_meta,
        course_scores=course_scores,
        course_credits=course_credits,
        prefs=eff_prefs,
        credit_cap=cap,
        home_group=home_group,
        allow_mixing=eff_prefs.allow_group_mixing,
        min_credit_floor=9,
        max_options=3,
        time_limit_s=0.5,
    )

    if not solutions and not eff_prefs.allow_group_mixing:
        relaxed_constraints.append("allow_group_mixing")
        solutions, solver_status = _solve_personal_cpsat(
            sec_rows_by_id=sec_rows_by_id,
            sec_meta=sec_meta,
            course_scores=course_scores,
            course_credits=course_credits,
            prefs=eff_prefs,
            credit_cap=cap,
            home_group=home_group,
            allow_mixing=True,
            min_credit_floor=9,
            max_options=3,
            time_limit_s=0.5,
        )

    if not solutions:
        relaxed_constraints.append("min_credits_relaxed")
        solutions, solver_status = _solve_personal_cpsat(
            sec_rows_by_id=sec_rows_by_id,
            sec_meta=sec_meta,
            course_scores=course_scores,
            course_credits=course_credits,
            prefs=eff_prefs,
            credit_cap=cap,
            home_group=home_group,
            allow_mixing=True,
            min_credit_floor=3,
            max_options=3,
            time_limit_s=0.5,
        )

    # Final fallback: student's current active schedule
    if not solutions and current_section_ids:
        relaxed_constraints.append("fallback_to_current_schedule")
        cur_by_sec, _ = _fetch_sessions_for_courses(current_course_ids, include_full_non_held=True)
        for sid, s_list in cur_by_sec.items():
            if sid not in sec_rows_by_id:
                sec_rows_by_id[sid] = s_list
        valid_cur = [sid for sid in current_section_ids if sid in sec_rows_by_id]
        if valid_cur:
            solutions = [valid_cur]
            solver_status = "FALLBACK_CURRENT"

    recommended_options: List[Dict[str, Any]] = []
    for idx, chosen_sids in enumerate(solutions):
        opt_sessions: List[Dict[str, Any]] = []
        for sid in chosen_sids:
            opt_sessions.extend(sec_rows_by_id.get(sid, []))
        opt_sessions.sort(key=lambda s: (DAY_TO_IDX.get(s["day_of_week"], 9), int(s["period"]), s["course_id"]))

        metrics = compute_schedule_metrics(
            opt_sessions,
            preferred_period=eff_prefs.preferred_period,
            course_match_map=course_match_map,
        )
        title, subtitle, badge_style = _build_option_label(idx, metrics, eff_prefs)
        badges = _build_badges(metrics, eff_prefs, relaxed_constraints)

        recommended_options.append(
            {
                "option_id": f"opt-{idx + 1}-{eff_prefs.preferred_period.lower()}-{eff_prefs.density}",
                "title": title,
                "subtitle": subtitle,
                "badge_style": badge_style,
                "is_active_schedule": set(chosen_sids) == current_section_set,
                "total_courses": metrics.unique_courses,
                "total_credits": metrics.total_credits,
                "active_days": metrics.active_days,
                "average_match_score": metrics.syllabus_fit_pct,
                "section_ids": chosen_sids,
                "metrics": metrics.model_dump(),
                "badges": [b.model_dump() for b in badges],
                "sessions": opt_sessions,
            }
        )

    solve_ms = int((time.perf_counter() - t0) * 1000)

    return {
        "status": "success",
        "student_profile": {
            "student_id": student["student_id"],
            "student_name": student["student_name"],
            "email": student["email"],
            "department_id": student_dept,
            "department_name": student["department_name"],
            "year_level": int(student["year_level"]),
            "gpa": round(student_gpa, 2),
            "academic_standing": student["academic_standing"],
            "mbti": student["mbti"],
            "learning_style": student["learning_style"],
            "advising_notes": student["advising_notes"],
        },
        "specialization_track": student["department_name"],
        "dataset_defaults": dataset_defaults,
        "effective_preferences": eff_prefs.model_dump(),
        "current_section_ids": current_section_ids,
        "current_course_ids": current_course_ids,
        "solver_diagnostics": SolverDiagnostics(
            solver_status=solver_status,
            solve_ms=solve_ms,
            relaxed_constraints=relaxed_constraints,
        ).model_dump(),
        "recommended_options": recommended_options,
    }
