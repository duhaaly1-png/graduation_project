from collections import defaultdict
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from ortools.sat.python import cp_model

from database import (
    PASSING_GRADE,
    canonical_semester_for_year,
    get_connection,
    is_sim_course,
    is_sim_department,
    parse_prerequisites,
    resolve_db_path,
)
from db_prepare import prepare_database
from timetable_solver.metrics_validator import DAY_ORDER, DAY_TO_IDX, audit_timetable_invariants

TIMETABLE_ID = "TT-2026-FALL"


def _group_period_bonus(group_number: int, period: int) -> int:
    """Soft time-window diversity across Lecture Groups so students have real Morning/Afternoon/Evening choices."""
    if group_number == 1:
        return {1: 12, 2: 10, 3: 0, 4: -8}.get(period, 0)
    if group_number == 2:
        return {1: 0, 2: 10, 3: 12, 4: 2}.get(period, 0)
    return {1: -8, 2: 0, 3: 10, 4: 12}.get(period, 0)


def solve_and_publish_master_timetable(
    db_path: Optional[Path] = None,
    run_prepare: bool = True,
    max_time_seconds: float = 30.0,
) -> Dict[str, Any]:
    """
    Offline factored Google OR-Tools CP-SAT Master Timetable generator:
      1. Optionally runs idempotent db_prepare.prepare_database().
      2. Solves over the 20 fixed weekly slots (SUN-P1..THU-P4) with hard room-tier cardinality,
         Professor/TA AllDifferent, block pinning by (stream, year, block, group), and cohort AllDifferent.
      3. Assigns deterministic Lecture Halls & Computer Labs, writes timetable_sessions & published_timetables.
      4. Migrates all 5,000 students from baseline_registrations clash-free with >= 1 seat headroom per section,
         recomputes enrolled_count = COUNT(*), and syncs active-semester enrollments.
      5. Runs audit_timetable_invariants() and asserts 0 violations across all 10 gates.
    """
    t0 = time.perf_counter()
    target = resolve_db_path(db_path)

    prep_summary: Optional[Dict[str, int]] = None
    if run_prepare:
        prep_summary = prepare_database(db_path=target)

    with get_connection(db_path=target) as conn:
        cur = conn.cursor()

        # Load 20 fixed time slots in canonical Sunday..Thursday x Period 1..4 order
        raw_slots = [dict(r) for r in cur.execute("SELECT * FROM time_slots").fetchall()]
        raw_slots.sort(key=lambda r: (DAY_TO_IDX.get(r["day_of_week"], 99), int(r["period"])))
        if len(raw_slots) != 20:
            raise RuntimeError(f"Expected 20 fixed time slots, found {len(raw_slots)}.")
        idx_to_slot = {i: raw_slots[i] for i in range(20)}

        lecture_halls = [
            dict(r)
            for r in cur.execute(
                "SELECT * FROM classrooms WHERE room_type = 'Lecture Hall' ORDER BY capacity DESC, room_id ASC"
            ).fetchall()
        ]
        computer_labs = [
            dict(r)
            for r in cur.execute(
                "SELECT * FROM classrooms WHERE room_type = 'Computer Lab' ORDER BY capacity DESC, room_id ASC"
            ).fetchall()
        ]

        # Canonical (stream, year_level, course_block_id) per course_id
        course_block_info: Dict[str, Tuple[str, int, str]] = {}
        for r in cur.execute(
            "SELECT DISTINCT course_id, stream, year_level, course_block_id FROM program_courses"
        ).fetchall():
            course_block_info[str(r["course_id"])] = (
                str(r["stream"]),
                int(r["year_level"]),
                str(r["course_block_id"]),
            )

        sections = [
            dict(r)
            for r in cur.execute(
                """
                SELECT cs.*, c.has_lab, c.credits, c.year_level AS course_year,
                       c.department_id AS course_dept, c.prerequisite_course_id
                FROM course_sections cs
                JOIN courses c ON cs.course_id = c.course_id
                ORDER BY cs.section_id
                """
            ).fetchall()
        ]

    # Group sections by pinning equivalence keys
    # Lecture eq key: (stream, year_level, block_id, group_number)
    # Lab eq key:     (stream, year_level, block_id, group_number, lab_subgroup)
    lec_eq_to_lkeys: Dict[Tuple[str, int, str, int], List[str]] = defaultdict(list)
    lkey_to_prof: Dict[str, str] = {}
    lkey_to_sections: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    lkey_to_eq: Dict[str, Tuple[str, int, str, int]] = {}

    lab_eq_to_secs: Dict[Tuple[str, int, str, int, str], List[Dict[str, Any]]] = defaultdict(list)

    cohort_groups: Dict[Tuple[str, int], Set[int]] = defaultdict(set)
    cohort_blocks: Dict[Tuple[str, int, int], Set[str]] = defaultdict(set)

    for sec in sections:
        cid = str(sec["course_id"])
        stream, yr, blk = course_block_info[cid]
        g = int(sec["group_number"])
        lkey = str(sec["lecture_group_key"])
        lec_eq = (stream, yr, blk, g)

        if lkey not in lkey_to_eq:
            lkey_to_eq[lkey] = lec_eq
            lkey_to_prof[lkey] = str(sec["instructor_id"])
            lec_eq_to_lkeys[lec_eq].append(lkey)
        lkey_to_sections[lkey].append(sec)

        cohort_groups[(stream, yr)].add(g)
        cohort_blocks[(stream, yr, g)].add(blk)

        if sec["lab_subgroup"] in ("A", "B"):
            lab_eq = (stream, yr, blk, g, str(sec["lab_subgroup"]))
            lab_eq_to_secs[lab_eq].append(sec)

    # --- Build Factored CP-SAT Model ---
    model = cp_model.CpModel()

    lec_vars: Dict[Tuple[str, int, str, int], cp_model.IntVar] = {}
    for eq in sorted(lec_eq_to_lkeys.keys()):
        lec_vars[eq] = model.NewIntVar(0, 19, f"lec_{eq[0]}_{eq[1]}_{eq[2]}_G{eq[3]}")

    lab_vars: Dict[Tuple[str, int, str, int, str], cp_model.IntVar] = {}
    for lab_eq in sorted(lab_eq_to_secs.keys()):
        lab_vars[lab_eq] = model.NewIntVar(
            0, 19, f"lab_{lab_eq[0]}_{lab_eq[1]}_{lab_eq[2]}_G{lab_eq[3]}_{lab_eq[4]}"
        )

    # 1. Cohort AllDifferent: every (stream, year, group, subgroup) has <= 7 blocks * 2 = 14 <= 20 slots
    for (stream, yr, g), blocks in sorted(cohort_blocks.items()):
        sorted_blks = sorted(blocks)
        for sub in ("A", "B"):
            vars_for_subgroup: List[cp_model.IntVar] = []
            for blk in sorted_blks:
                lec_eq = (stream, yr, blk, g)
                if lec_eq in lec_vars:
                    vars_for_subgroup.append(lec_vars[lec_eq])
                lab_eq = (stream, yr, blk, g, sub)
                if lab_eq in lab_vars:
                    vars_for_subgroup.append(lab_vars[lab_eq])
            if len(vars_for_subgroup) > 1:
                model.AddAllDifferent(vars_for_subgroup)

    # 2. Professor AllDifferent across all Lecture pinning classes taught by each Professor
    prof_to_eqs: Dict[str, List[Tuple[str, int, str, int]]] = defaultdict(list)
    for lkey, prof_id in lkey_to_prof.items():
        prof_to_eqs[prof_id].append(lkey_to_eq[lkey])

    for prof_id, eqs in prof_to_eqs.items():
        if len(eqs) != len(set(eqs)):
            raise RuntimeError(f"Professor {prof_id} assigned twice inside same Lecture pinning class!")
        if len(eqs) > 1:
            model.AddAllDifferent([lec_vars[e] for e in eqs])

    # 3. TA AllDifferent across all Lab pinning classes taught by each TA
    ta_to_lab_eqs: Dict[str, List[Tuple[str, int, str, int, str]]] = defaultdict(list)
    for lab_eq, sec_list in lab_eq_to_secs.items():
        for sec in sec_list:
            ta_id = str(sec["ta_instructor_id"])
            ta_to_lab_eqs[ta_id].append(lab_eq)

    for ta_id, eqs in ta_to_lab_eqs.items():
        if len(eqs) != len(set(eqs)):
            raise RuntimeError(f"TA {ta_id} assigned twice inside same Lab pinning class!")
        if len(eqs) > 1:
            model.AddAllDifferent([lab_vars[e] for e in eqs])

    # 4. Room-tier cardinality constraints over all 20 slots
    num_halls = len(lecture_halls)
    num_labs = len(computer_labs)

    lec_in_slot: Dict[Tuple[Tuple[str, int, str, int], int], cp_model.IntVar] = {}
    for eq, var in lec_vars.items():
        bools = []
        for s in range(20):
            b = model.NewBoolVar(f"lb_{eq[0]}_{eq[1]}_{eq[2]}_G{eq[3]}_s{s}")
            model.Add(var == s).OnlyEnforceIf(b)
            model.Add(var != s).OnlyEnforceIf(b.Not())
            lec_in_slot[(eq, s)] = b
            bools.append(b)
        model.AddExactlyOne(bools)

    for s in range(20):
        model.Add(
            sum(len(lec_eq_to_lkeys[eq]) * lec_in_slot[(eq, s)] for eq in lec_vars) <= num_halls
        )

    lab_in_slot: Dict[Tuple[Tuple[str, int, str, int, str], int], cp_model.IntVar] = {}
    for lab_eq, var in lab_vars.items():
        bools = []
        for s in range(20):
            b = model.NewBoolVar(f"ab_{lab_eq[0]}_{lab_eq[1]}_{lab_eq[2]}_G{lab_eq[3]}_{lab_eq[4]}_s{s}")
            model.Add(var == s).OnlyEnforceIf(b)
            model.Add(var != s).OnlyEnforceIf(b.Not())
            lab_in_slot[(lab_eq, s)] = b
            bools.append(b)
        model.AddExactlyOne(bools)

    for s in range(20):
        model.Add(
            sum(len(lab_eq_to_secs[lab_eq]) * lab_in_slot[(lab_eq, s)] for lab_eq in lab_vars) <= num_labs
        )

    # 5. Soft objective: group time-window diversity + Lecture-before-Lab ordering
    obj_terms = []
    for eq in lec_vars:
        g = eq[3]
        w = len(lec_eq_to_lkeys[eq])
        for s in range(20):
            period = (s % 4) + 1
            bonus = _group_period_bonus(g, period)
            if bonus != 0:
                obj_terms.append(bonus * w * lec_in_slot[(eq, s)])

    for lab_eq in lab_vars:
        g = lab_eq[3]
        w = len(lab_eq_to_secs[lab_eq])
        for s in range(20):
            period = (s % 4) + 1
            bonus = _group_period_bonus(g, period)
            if bonus != 0:
                obj_terms.append(bonus * w * lab_in_slot[(lab_eq, s)])

        # Mild bonus for Lab scheduled after its Lecture in the week
        lec_eq = (lab_eq[0], lab_eq[1], lab_eq[2], lab_eq[3])
        if lec_eq in lec_vars:
            after = model.NewBoolVar(f"after_{lab_eq[0]}_{lab_eq[1]}_{lab_eq[2]}_G{lab_eq[3]}_{lab_eq[4]}")
            model.Add(lab_vars[lab_eq] > lec_vars[lec_eq]).OnlyEnforceIf(after)
            model.Add(lab_vars[lab_eq] <= lec_vars[lec_eq]).OnlyEnforceIf(after.Not())
            obj_terms.append(4 * w * after)

    model.Maximize(sum(obj_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(max_time_seconds)
    solver.parameters.random_seed = 42
    solver.parameters.num_search_workers = 4

    status = solver.Solve(model)
    status_name = solver.StatusName(status)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"Master CP-SAT solver failed with status: {status_name}")

    # Deterministic room assignment per slot
    slot_used_halls: Dict[int, int] = defaultdict(int)
    lkey_slot_room: Dict[str, Tuple[str, str]] = {}
    for eq in sorted(lec_vars.keys()):
        s_idx = int(solver.Value(lec_vars[eq]))
        slot_id = idx_to_slot[s_idx]["slot_id"]
        for lkey in sorted(lec_eq_to_lkeys[eq]):
            hall_idx = slot_used_halls[s_idx]
            if hall_idx >= num_halls:
                raise RuntimeError(f"Exceeded lecture halls at slot {slot_id}")
            room_id = lecture_halls[hall_idx]["room_id"]
            slot_used_halls[s_idx] += 1
            lkey_slot_room[lkey] = (slot_id, room_id)

    slot_used_labs: Dict[int, int] = defaultdict(int)
    sec_lab_slot_room: Dict[str, Tuple[str, str]] = {}
    for lab_eq in sorted(lab_vars.keys()):
        s_idx = int(solver.Value(lab_vars[lab_eq]))
        slot_id = idx_to_slot[s_idx]["slot_id"]
        for sec in sorted(lab_eq_to_secs[lab_eq], key=lambda x: x["section_id"]):
            lab_idx = slot_used_labs[s_idx]
            if lab_idx >= num_labs:
                raise RuntimeError(f"Exceeded computer labs at slot {slot_id}")
            room_id = computer_labs[lab_idx]["room_id"]
            slot_used_labs[s_idx] += 1
            sec_lab_slot_room[sec["section_id"]] = (slot_id, room_id)

    # Build session rows and section -> set(slot_id) map
    sessions_to_insert: List[Tuple[Any, ...]] = []
    section_slots: Dict[str, Set[str]] = defaultdict(set)

    for sec in sections:
        sid = str(sec["section_id"])
        lkey = str(sec["lecture_group_key"])
        lec_slot_id, lec_room_id = lkey_slot_room[lkey]
        sessions_to_insert.append(
            (
                f"SESS-{sid}-LEC",
                TIMETABLE_ID,
                sid,
                lec_room_id,
                lec_slot_id,
                "Lecture",
                str(sec["instructor_id"]),
                lkey,
                sec["lab_subgroup"],
            )
        )
        section_slots[sid].add(lec_slot_id)

        if sid in sec_lab_slot_room:
            lab_slot_id, lab_room_id = sec_lab_slot_room[sid]
            sessions_to_insert.append(
                (
                    f"SESS-{sid}-LAB",
                    TIMETABLE_ID,
                    sid,
                    lab_room_id,
                    lab_slot_id,
                    "Lab",
                    str(sec["ta_instructor_id"]),
                    lkey,
                    sec["lab_subgroup"],
                )
            )
            section_slots[sid].add(lab_slot_id)

    wall_ms = int((time.perf_counter() - t0) * 1000)

    # --- Persist Sessions & Execute Slot-Aware 5,000-Student Migration Atomically ---
    with get_connection(db_path=target, explicit_tx=True) as conn:
        cur = conn.cursor()
        try:
            cur.execute("BEGIN IMMEDIATE")

            # Upsert published_timetables without breaking FKs
            cur.execute(
                """
                INSERT INTO published_timetables
                    (timetable_id, academic_year, semester, status, created_at, published_at,
                     solver_status, objective_score, wall_time_ms, constraint_audit_passed)
                VALUES (?, '2026-2027', 'Fall 2026', 'Published', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP,
                        ?, ?, ?, 0)
                ON CONFLICT(timetable_id) DO UPDATE SET
                    status = 'Published',
                    published_at = CURRENT_TIMESTAMP,
                    solver_status = excluded.solver_status,
                    objective_score = excluded.objective_score,
                    wall_time_ms = excluded.wall_time_ms,
                    constraint_audit_passed = 0
                """,
                (TIMETABLE_ID, status_name, float(solver.ObjectiveValue()), wall_ms),
            )

            # Clear old sessions for this timetable before inserting solved ones
            cur.execute("DELETE FROM timetable_sessions WHERE timetable_id = ?", (TIMETABLE_ID,))
            cur.executemany(
                """
                INSERT INTO timetable_sessions
                    (session_id, timetable_id, section_id, room_id, slot_id, session_type,
                     instructor_id, lecture_group_key, lab_subgroup)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                sessions_to_insert,
            )

            # Prepare lookups for clash-free 5,000-student migration
            sec_by_course: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
            sec_meta: Dict[str, Dict[str, Any]] = {}
            for sec in sections:
                sec_by_course[str(sec["course_id"])].append(sec)
                sec_meta[str(sec["section_id"])] = sec

            # Program courses per (dept, year) for fallback swap if two baseline electives landed in the same block
            prog_courses_by_dept_yr: Dict[Tuple[str, int], List[str]] = defaultdict(list)
            for r in cur.execute(
                "SELECT department_id, year_level, course_id FROM program_courses ORDER BY is_required DESC, course_id ASC"
            ).fetchall():
                prog_courses_by_dept_yr[(str(r["department_id"]), int(r["year_level"]))].append(str(r["course_id"]))

            # Preload students, baseline registrations, and passed grades
            students = [
                dict(r)
                for r in cur.execute(
                    "SELECT student_id, department_id, year_level, home_group_number, home_lab_subgroup FROM students ORDER BY student_id"
                ).fetchall()
            ]
            baseline_by_student: Dict[str, List[str]] = defaultdict(list)
            for r in cur.execute(
                "SELECT student_id, course_id FROM baseline_registrations ORDER BY student_id, course_id"
            ).fetchall():
                baseline_by_student[str(r["student_id"])].append(str(r["course_id"]))

            passed_by_student: Dict[str, Set[str]] = defaultdict(set)
            for r in cur.execute(
                "SELECT student_id, course_id FROM grades WHERE numeric_grade >= ?",
                (PASSING_GRADE,),
            ).fetchall():
                passed_by_student[str(r["student_id"])].add(str(r["course_id"]))

            # Track live counts leaving >= 1 seat headroom (< max_capacity - 1) on every section
            live_sec_count: Dict[str, int] = {str(s["section_id"]): 0 for s in sections}
            live_lec_count: Dict[str, int] = defaultdict(int)
            hall_cap_by_id = {r["room_id"]: int(r["capacity"]) for r in lecture_halls}
            lkey_hall_cap = {lk: hall_cap_by_id[rm] for lk, (_, rm) in lkey_slot_room.items()}

            def can_take_section(sec: Dict[str, Any], sdept: str, used_slots: Set[str]) -> bool:
                sid = str(sec["section_id"])
                scope = str(sec["dept_scope"] or "SHARED")
                if scope != "SHARED" and scope != sdept:
                    return False
                if is_sim_department(sdept) != is_sim_course(sec["course_id"], sec["course_dept"]):
                    return False
                # Strictly < max_capacity - 1 so baseline ends with 0 full sections (headroom for live optimization)
                if live_sec_count[sid] >= int(sec["max_capacity"]) - 1:
                    return False
                lkey = str(sec["lecture_group_key"])
                if live_lec_count[lkey] >= lkey_hall_cap[lkey] - 1:
                    return False
                if section_slots[sid] & used_slots:
                    return False
                return True

            def pick_section_for_course(
                cid: str, sdept: str, home_g: int, home_sub: str, used_slots: Set[str]
            ) -> Optional[Dict[str, Any]]:
                cands = [s for s in sec_by_course.get(cid, []) if can_take_section(s, sdept, used_slots)]
                if not cands:
                    return None
                cands.sort(
                    key=lambda s: (
                        0 if int(s["group_number"]) == home_g else 1,
                        0 if (s["lab_subgroup"] == home_sub or s["lab_subgroup"] is None) else 1,
                        live_sec_count[str(s["section_id"])],
                        str(s["section_id"]),
                    )
                )
                return cands[0]

            reg_inserts: List[Tuple[str, str, str]] = []
            enr_deletes: List[Tuple[str, str]] = []
            enr_inserts: List[Tuple[str, str, str, str]] = []
            migrated_swaps = 0

            for st in students:
                stid = str(st["student_id"])
                sdept = str(st["department_id"])
                syr = int(st["year_level"])
                home_g = int(st["home_group_number"] or 1)
                home_sub = str(st["home_lab_subgroup"] or "A")
                passed = passed_by_student.get(stid, set())

                used_slots: Set[str] = set()
                chosen_courses: Set[str] = set()
                chosen_sections: List[Dict[str, Any]] = []

                base_courses = baseline_by_student.get(stid, [])
                # Prioritize Core courses first so they claim their home blocks cleanly
                base_courses_sorted = sorted(
                    base_courses,
                    key=lambda c: (0 if course_block_info.get(c, ("", 0, "BLK-E"))[2].startswith("BLK-C") else 1, c),
                )

                for cid in base_courses_sorted:
                    picked = pick_section_for_course(cid, sdept, home_g, home_sub, used_slots)
                    if picked is not None:
                        sid = str(picked["section_id"])
                        live_sec_count[sid] += 1
                        live_lec_count[str(picked["lecture_group_key"])] += 1
                        used_slots |= section_slots[sid]
                        chosen_courses.add(cid)
                        chosen_sections.append(picked)
                    else:
                        # Fallback: find a non-colliding eligible course from the student's (dept, year) or lower year
                        fallback_pool = list(prog_courses_by_dept_yr.get((sdept, syr), []))
                        for lower_yr in range(syr - 1, 0, -1):
                            fallback_pool.extend(prog_courses_by_dept_yr.get((sdept, lower_yr), []))

                        found_alt = None
                        for alt_cid in fallback_pool:
                            if alt_cid in chosen_courses or alt_cid in passed:
                                continue
                            alt_secs = sec_by_course.get(alt_cid, [])
                            if not alt_secs:
                                continue
                            reqs = parse_prerequisites(alt_secs[0]["prerequisite_course_id"])
                            if any(p not in passed for p in reqs):
                                continue
                            alt_pick = pick_section_for_course(alt_cid, sdept, home_g, home_sub, used_slots)
                            if alt_pick is not None:
                                found_alt = alt_pick
                                break

                        if found_alt is not None:
                            sid = str(found_alt["section_id"])
                            live_sec_count[sid] += 1
                            live_lec_count[str(found_alt["lecture_group_key"])] += 1
                            used_slots |= section_slots[sid]
                            chosen_courses.add(str(found_alt["course_id"]))
                            chosen_sections.append(found_alt)
                            migrated_swaps += 1

                active_sem = canonical_semester_for_year(syr)
                enr_deletes.append((stid, active_sem))
                for sec in chosen_sections:
                    sid = str(sec["section_id"])
                    cid = str(sec["course_id"])
                    reg_inserts.append((f"REG-{stid}-{sid}", stid, sid))
                    enr_inserts.append((f"ENR-{stid}-{active_sem}-{cid}", stid, cid, active_sem))

            cur.execute("DELETE FROM course_registrations")
            cur.executemany(
                """
                INSERT INTO course_registrations (registration_id, student_id, section_id, registration_date, status)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP, 'Registered')
                """,
                reg_inserts,
            )

            # Sync ONLY active-semester enrollments (preserve historical terms)
            cur.executemany(
                "DELETE FROM enrollments WHERE student_id = ? AND semester = ?",
                enr_deletes,
            )
            cur.executemany(
                """
                INSERT OR REPLACE INTO enrollments (enrollment_id, student_id, course_id, semester, enrollment_status)
                VALUES (?, ?, ?, ?, 'Enrolled')
                """,
                enr_inserts,
            )

            # Recompute exact enrolled_count from course_registrations
            cur.execute(
                """
                UPDATE course_sections
                SET enrolled_count = (
                    SELECT COUNT(*) FROM course_registrations cr
                    WHERE cr.section_id = course_sections.section_id AND cr.status = 'Registered'
                )
                """
            )

            cur.execute("COMMIT")
        except Exception:
            cur.execute("ROLLBACK")
            raise

    audit = audit_timetable_invariants(db_path=target, timetable_id=TIMETABLE_ID)
    if not audit["passed"]:
        raise RuntimeError(f"Master timetable invariant audit failed: {audit['violations']}")

    with get_connection(db_path=target) as conn:
        conn.execute(
            "UPDATE published_timetables SET constraint_audit_passed = 1 WHERE timetable_id = ?",
            (TIMETABLE_ID,),
        )
        conn.commit()

    total_wall_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "timetable_id": TIMETABLE_ID,
        "solver_status": status_name,
        "objective_score": float(solver.ObjectiveValue()),
        "wall_time_ms": total_wall_ms,
        "sessions_written": len(sessions_to_insert),
        "registrations_written": len(reg_inserts),
        "migrated_swaps": migrated_swaps,
        "prepare_summary": prep_summary,
        "audit": audit,
    }
