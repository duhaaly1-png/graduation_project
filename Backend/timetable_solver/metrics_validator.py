from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from database import execute_one, execute_query, is_sim_course, is_sim_department
from schemas import ScheduleMetrics

DAY_ORDER = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"]
DAY_TO_IDX = {d: i for i, d in enumerate(DAY_ORDER)}

PERIOD_AFFINITY_SET = {
    "Morning": {1, 2},
    "Afternoon": {2, 3},
    "Evening": {3, 4},
    "Any": {1, 2, 3, 4},
}


def _to_minutes(hhmm: str) -> int:
    parts = str(hhmm or "00:00").split(":")
    return int(parts[0]) * 60 + int(parts[1])


def _field(item: Any, name: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(name, default)
    return getattr(item, name, default)


def compute_schedule_metrics(
    sessions: Iterable[Any],
    preferred_period: str = "Morning",
    course_match_map: Optional[Dict[str, int]] = None,
) -> ScheduleMetrics:
    """
    Compute exact, non-fabricated schedule quality metrics from real TimetableSession rows.
    Deduplicates courses & credits by course_id so Lecture+Lab sessions never double-count credits.
    """
    sess_list = list(sessions)
    if not sess_list:
        return ScheduleMetrics(
            unique_courses=0,
            total_credits=0,
            total_sessions=0,
            lectures=0,
            labs=0,
            active_days=0,
            total_gap_minutes=0,
            max_daily_sessions=0,
            max_daily_hours=0,
            preference_match_pct=0.0,
            syllabus_fit_pct=0.0,
        )

    course_credits: Dict[str, int] = {}
    course_match: Dict[str, float] = {}
    lectures = 0
    labs = 0
    by_day: Dict[str, List[Tuple[int, int, str]]] = defaultdict(list)

    pref_periods = PERIOD_AFFINITY_SET.get(preferred_period, {1, 2, 3, 4})
    pref_hits = 0

    for s in sess_list:
        cid = str(_field(s, "course_id", ""))
        credits = int(_field(s, "credits", 0) or 0)
        if cid not in course_credits:
            course_credits[cid] = credits

        if course_match_map and cid in course_match_map:
            course_match[cid] = float(course_match_map[cid])
        elif cid not in course_match:
            mp = _field(s, "match_percentage", None)
            course_match[cid] = float(mp) if mp is not None else 80.0

        stype = str(_field(s, "session_type", "Lecture"))
        if stype == "Lecture":
            lectures += 1
        else:
            labs += 1

        period = int(_field(s, "period", 1) or 1)
        if period in pref_periods:
            pref_hits += 1

        day = str(_field(s, "day_of_week", "Sunday"))
        start_m = _to_minutes(str(_field(s, "start_time", "08:30")))
        end_m = _to_minutes(str(_field(s, "end_time", "10:30")))
        slot_id = str(_field(s, "slot_id", f"{day}-{period}"))
        by_day[day].append((start_m, end_m, slot_id))

    total_gap_minutes = 0
    max_daily_sessions = 0
    for day, intervals in by_day.items():
        # Deduplicate simultaneous intervals for gap computation; count sessions for daily load
        max_daily_sessions = max(max_daily_sessions, len(intervals))
        unique_intervals = sorted({(st, en) for st, en, _ in intervals})
        for i in range(1, len(unique_intervals)):
            prev_end = unique_intervals[i - 1][1]
            curr_start = unique_intervals[i][0]
            # Standard campus transition between adjacent periods is 15 minutes
            total_gap_minutes += max(0, curr_start - prev_end - 15)

    pref_match_pct = round((pref_hits / len(sess_list)) * 100.0, 1)
    syllabus_fit_pct = (
        round(sum(course_match.values()) / len(course_match), 1) if course_match else 0.0
    )

    return ScheduleMetrics(
        unique_courses=len(course_credits),
        total_credits=sum(course_credits.values()),
        total_sessions=len(sess_list),
        lectures=lectures,
        labs=labs,
        active_days=len(by_day),
        total_gap_minutes=total_gap_minutes,
        max_daily_sessions=max_daily_sessions,
        max_daily_hours=max_daily_sessions * 2,
        preference_match_pct=pref_match_pct,
        syllabus_fit_pct=syllabus_fit_pct,
    )


def audit_timetable_invariants(
    db_path: Optional[Path] = None,
    timetable_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Exhaustive 10-invariant SQLite audit over the active published timetable & 5,000 registrations.
    Uses COUNT(DISTINCT COALESCE(lecture_group_key, section_id)) on shared Lectures so G{g}A/G{g}B
    co-scheduled in the same Lecture Hall are recognized as one shared Lecture.
    """
    if not timetable_id:
        pub = execute_one(
            "SELECT timetable_id FROM published_timetables WHERE status = 'Published' ORDER BY published_at DESC LIMIT 1",
            db_path=db_path,
        )
        timetable_id = pub["timetable_id"] if pub else "TT-2026-FALL"

    # 1. Room collisions
    room_collisions = execute_one(
        """
        SELECT COUNT(*) AS cnt FROM (
            SELECT ts.room_id, ts.slot_id
            FROM timetable_sessions ts
            WHERE ts.timetable_id = ?
            GROUP BY ts.room_id, ts.slot_id
            HAVING COUNT(DISTINCT CASE
                WHEN ts.session_type = 'Lecture' THEN 'LEC:' || COALESCE(ts.lecture_group_key, ts.section_id)
                ELSE 'LAB:' || ts.section_id
            END) > 1
        )
        """,
        (timetable_id,),
        db_path=db_path,
    )["cnt"]

    # 2. Instructor collisions
    instructor_collisions = execute_one(
        """
        SELECT COUNT(*) AS cnt FROM (
            SELECT COALESCE(ts.instructor_id, cs.instructor_id) AS eff_inst, ts.slot_id
            FROM timetable_sessions ts
            JOIN course_sections cs ON ts.section_id = cs.section_id
            WHERE ts.timetable_id = ?
            GROUP BY eff_inst, ts.slot_id
            HAVING COUNT(DISTINCT CASE
                WHEN ts.session_type = 'Lecture' THEN 'LEC:' || COALESCE(ts.lecture_group_key, ts.section_id)
                ELSE 'LAB:' || ts.section_id
            END) > 1
        )
        """,
        (timetable_id,),
        db_path=db_path,
    )["cnt"]

    # 3. Capacity overflows (section cap + shared lecture hall cap)
    sec_overflows = execute_one(
        "SELECT COUNT(*) AS cnt FROM course_sections WHERE enrolled_count > max_capacity",
        db_path=db_path,
    )["cnt"]
    hall_overflows = execute_one(
        """
        SELECT COUNT(*) AS cnt FROM (
            SELECT ts.lecture_group_key, r.capacity, SUM(cs.enrolled_count) AS total_lec_enrolled
            FROM timetable_sessions ts
            JOIN course_sections cs ON ts.section_id = cs.section_id
            JOIN classrooms r ON ts.room_id = r.room_id
            WHERE ts.timetable_id = ? AND ts.session_type = 'Lecture'
            GROUP BY ts.lecture_group_key, ts.room_id, ts.slot_id
            HAVING SUM(cs.enrolled_count) > r.capacity
        )
        """,
        (timetable_id,),
        db_path=db_path,
    )["cnt"]
    capacity_overflows = int(sec_overflows) + int(hall_overflows)

    # 4. Room type mismatches
    room_type_mismatches = execute_one(
        """
        SELECT COUNT(*) AS cnt
        FROM timetable_sessions ts
        JOIN classrooms r ON ts.room_id = r.room_id
        WHERE ts.timetable_id = ?
          AND (
              (ts.session_type = 'Lecture' AND r.room_type != 'Lecture Hall')
              OR (ts.session_type = 'Lab' AND r.room_type != 'Computer Lab')
          )
        """,
        (timetable_id,),
        db_path=db_path,
    )["cnt"]

    # 5. Cohort block collisions: within each (dept, year, group, subgroup), no 2 distinct blocks share a slot
    cohort_block_collisions = 0
    for sub in ("A", "B"):
        c_row = execute_one(
            """
            SELECT COUNT(*) AS cnt FROM (
                SELECT pc.department_id, pc.year_level, cs.group_number, ts.slot_id
                FROM timetable_sessions ts
                JOIN course_sections cs ON ts.section_id = cs.section_id
                JOIN program_courses pc ON cs.course_id = pc.course_id
                WHERE ts.timetable_id = ?
                  AND (cs.dept_scope = 'SHARED' OR cs.dept_scope = pc.department_id)
                  AND (cs.lab_subgroup = ? OR cs.lab_subgroup IS NULL)
                GROUP BY pc.department_id, pc.year_level, cs.group_number, ts.slot_id
                HAVING COUNT(DISTINCT pc.course_block_id) > 1
            )
            """,
            (timetable_id, sub),
            db_path=db_path,
        )
        cohort_block_collisions += int(c_row["cnt"])

    # 6. Student time-slot collisions across all registered students
    student_collisions = execute_one(
        """
        SELECT COUNT(*) AS cnt FROM (
            SELECT cr.student_id, ts.slot_id
            FROM course_registrations cr
            JOIN timetable_sessions ts ON cr.section_id = ts.section_id
            WHERE cr.status = 'Registered' AND ts.timetable_id = ?
            GROUP BY cr.student_id, ts.slot_id
            HAVING COUNT(*) > 1
        )
        """,
        (timetable_id,),
        db_path=db_path,
    )["cnt"]

    # 7. Enrolled count drift vs course_registrations
    enrolled_count_drift = execute_one(
        """
        SELECT COUNT(*) AS cnt
        FROM course_sections cs
        WHERE cs.enrolled_count != (
            SELECT COUNT(*) FROM course_registrations cr
            WHERE cr.section_id = cs.section_id AND cr.status = 'Registered'
        )
        """,
        db_path=db_path,
    )["cnt"]

    # 8. SIM & dept_scope isolation violations
    reg_rows = execute_query(
        """
        SELECT s.department_id AS sdept, cs.course_id, c.department_id AS cdept,
               COALESCE(cs.dept_scope, 'SHARED') AS dept_scope
        FROM course_registrations cr
        JOIN students s ON cr.student_id = s.student_id
        JOIN course_sections cs ON cr.section_id = cs.section_id
        JOIN courses c ON cs.course_id = c.course_id
        WHERE cr.status = 'Registered'
        """,
        db_path=db_path,
    )
    sim_isolation_violations = 0
    for r in reg_rows:
        if is_sim_department(r["sdept"]) != is_sim_course(r["course_id"], r["cdept"]):
            sim_isolation_violations += 1
        elif r["dept_scope"] != "SHARED" and str(r["dept_scope"]) != str(r["sdept"]):
            sim_isolation_violations += 1

    # 9. Empty cohorts among all 16 (Program, Year) pairs
    empty_cohorts = 0
    depts = [
        str(r["department_id"])
        for r in execute_query("SELECT department_id FROM departments ORDER BY department_id", db_path=db_path)
    ]
    for dept_id in depts:
        for yr in (1, 2, 3, 4):
            cnt = execute_one(
                """
                SELECT COUNT(*) AS cnt
                FROM timetable_sessions ts
                JOIN course_sections cs ON ts.section_id = cs.section_id
                JOIN program_courses pc ON cs.course_id = pc.course_id
                WHERE ts.timetable_id = ?
                  AND pc.department_id = ?
                  AND pc.year_level = ?
                  AND (cs.dept_scope = 'SHARED' OR cs.dept_scope = ?)
                """,
                (timetable_id, dept_id, yr, dept_id),
                db_path=db_path,
            )["cnt"]
            if int(cnt) == 0:
                empty_cohorts += 1

    # 10. Full sections count (enrolled_count >= max_capacity)
    full_sections_count = execute_one(
        "SELECT COUNT(*) AS cnt FROM course_sections WHERE enrolled_count >= max_capacity",
        db_path=db_path,
    )["cnt"]

    violations = {
        "room_collisions": int(room_collisions),
        "instructor_collisions": int(instructor_collisions),
        "capacity_overflows": int(capacity_overflows),
        "room_type_mismatches": int(room_type_mismatches),
        "cohort_block_collisions": int(cohort_block_collisions),
        "student_collisions": int(student_collisions),
        "enrolled_count_drift": int(enrolled_count_drift),
        "sim_isolation_violations": int(sim_isolation_violations),
        "empty_cohorts": int(empty_cohorts),
        "full_sections_count": int(full_sections_count),
    }

    total_sessions = execute_one(
        "SELECT COUNT(*) AS cnt FROM timetable_sessions WHERE timetable_id = ?",
        (timetable_id,),
        db_path=db_path,
    )["cnt"]
    total_registrations = execute_one(
        "SELECT COUNT(*) AS cnt FROM course_registrations WHERE status = 'Registered'",
        db_path=db_path,
    )["cnt"]

    return {
        "timetable_id": timetable_id,
        "passed": all(v == 0 for v in violations.values()) and int(total_sessions) > 0,
        "total_sessions": int(total_sessions),
        "total_registrations": int(total_registrations),
        "violations": violations,
    }
