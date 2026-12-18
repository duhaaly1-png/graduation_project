import hashlib
from pathlib import Path
import threading
import time

from fastapi.testclient import TestClient

from database import (
    CapacityConflictError,
    apply_student_schedule_atomic,
    canonical_semester_for_year,
    execute_one,
    execute_query,
    get_connection,
)
from intelligent_features import SISIntelligentFeatures
from recommendations.recommender import SISCourseRecommender
from schemas import PreferenceProfile
from timetable_solver.metrics_validator import (
    audit_timetable_invariants,
    compute_schedule_metrics,
)
from timetable_solver.personal_solver import optimize_personal_schedule

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _insert_grade(
    conn,
    grade_id: str,
    student_id: str,
    course_id: str,
    semester: str,
    numeric_grade: float,
    letter_grade: str,
    grade_points: float,
    credits: int = 3,
):
    conn.execute(
        """
        INSERT INTO grades (
            grade_id, student_id, course_id, semester, numeric_grade, letter_grade,
            credits, quiz_score, assignment_score, midterm_score, final_exam_score, grade_points
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            grade_id,
            student_id,
            course_id,
            semester,
            numeric_grade,
            letter_grade,
            credits,
            numeric_grade,
            numeric_grade,
            numeric_grade,
            numeric_grade,
            grade_points,
        ),
    )


def test_t01_ortools_and_health(api_client, test_db_path):
    from ortools.sat.python import cp_model

    assert cp_model is not None
    resp = api_client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["ortools_available"] is True
    assert body["active_timetable_id"] == "TT-2026-FALL"
    assert body["solver_status"] in ("OPTIMAL", "FEASIBLE")
    assert body["constraint_audit_passed"] is True
    assert body["active_sessions_count"] > 1000


def test_t02_master_audit_zero_violations_and_indexes(test_db_path):
    report = audit_timetable_invariants(db_path=test_db_path)
    assert report["passed"] is True, f"Audit failed: {report['violations']}"
    for name, count in report["violations"].items():
        assert count == 0, f"Invariant '{name}' had {count} violations"

    indexes = {
        r["name"]
        for r in execute_query(
            "SELECT name FROM sqlite_master WHERE type='index'",
            db_path=test_db_path,
        )
    }
    for required_idx in (
        "idx_cr_student",
        "idx_cr_section",
        "idx_pc_dept_yr",
        "idx_grades_student",
        "idx_activity_student",
        "idx_sem_summary_student",
        "idx_enrollments_student_sem",
        "idx_students_yr_sid",
        "idx_students_dept_yr_sid",
        "idx_ts_lab_room_slot",
    ):
        assert required_idx in indexes, f"Missing index {required_idx}"


def test_t03_all_16_cohorts_and_isolation(api_client, test_db_path):
    for dept in ("8", "9", "10", "11"):
        for yr in (1, 2, 3, 4):
            res = api_client.get(
                "/api/courses/timetables/groups",
                params={"department_id": dept, "year_level": yr, "group_id": 1, "lab_subgroup": "All"},
            )
            assert res.status_code == 200
            body = res.json()
            assert len(body["sessions"]) > 0, f"Empty cohort Dept {dept} Year {yr}"
            assert body["available_filters"]["lab_subgroups"] == ["All", "A", "B"]

            lec_keys = [
                (s["lecture_group_key"], s["slot_id"])
                for s in body["sessions"]
                if s["session_type"] == "Lecture"
            ]
            assert len(lec_keys) == len(set(lec_keys)), "Duplicate shared lecture in All view"

            for s in body["sessions"]:
                is_sim_c = str(s["department_id"]) == "11" or str(s["course_id"]).startswith("417")
                assert is_sim_c == (dept == "11")

    y2_res = api_client.get(
        "/api/courses/timetables/groups",
        params={"department_id": "10", "year_level": 2, "group_id": 1, "lab_subgroup": "All"},
    ).json()
    lec_00204 = [s for s in y2_res["sessions"] if s["course_id"] == "00204N" and s["session_type"] == "Lecture"]
    assert len(lec_00204) == 1, f"Expected 1 scoped Lecture for 00204N, got {len(lec_00204)}"

    y1_a = api_client.get(
        "/api/courses/timetables/groups",
        params={"department_id": "10", "year_level": 1, "group_id": 1, "lab_subgroup": "A"},
    ).json()
    non_lab_electives = [s for s in y1_a["sessions"] if s["credits"] == 2 and s["lab_subgroup"] is None]
    assert len(non_lab_electives) > 0, "Expected 2-credit non-lab electives to stay visible in Sub-group A"


def test_t04_recommender_multi_prereq_and_dag(writable_db_copy):
    rec_engine = SISCourseRecommender()
    int_engine = SISIntelligentFeatures()

    st = execute_one(
        "SELECT student_id FROM students WHERE department_id = '10' AND year_level = 2 LIMIT 1",
        db_path=writable_db_copy,
    )
    sid = st["student_id"]

    with get_connection(db_path=writable_db_copy) as conn:
        conn.execute("DELETE FROM grades WHERE student_id = ?", (sid,))
        conn.execute("DELETE FROM course_registrations WHERE student_id = ?", (sid,))
        conn.execute("DELETE FROM enrollments WHERE student_id = ?", (sid,))
        _insert_grade(conn, "G-T04-1", sid, "00101N", "1", 85.0, "B+", 3.3, 3)
        conn.commit()

    rec_blocked = rec_engine.recommend(sid, top_n=50, db_path=writable_db_copy)
    cids_blocked = {c["course_id"] for c in rec_blocked["top_recommendations"]}
    assert "01202N" not in cids_blocked, "01202N must be blocked when only 00101N is passed"

    with get_connection(db_path=writable_db_copy) as conn:
        _insert_grade(conn, "G-T04-2", sid, "00102N", "1", 88.0, "A-", 3.7, 3)
        conn.commit()

    rec_unlocked = rec_engine.recommend(sid, top_n=50, db_path=writable_db_copy)
    item_01202 = next((c for c in rec_unlocked["top_recommendations"] if c["course_id"] == "01202N"), None)
    assert item_01202 is not None, "01202N must unlock once both 00101N and 00102N are passed"
    assert item_01202["prerequisite_list"] == ["00101N", "00102N"]
    assert item_01202["course_type"] in ("Core", "Elective")
    assert isinstance(item_01202["is_required"], bool)
    assert rec_unlocked["student_id"] == sid

    dag = int_engine.prerequisite_tree(sid, db_path=writable_db_copy)
    assert dag["student_id"] == sid
    valid_statuses = {"Completed", "In-Progress", "Unlocked", "Locked"}
    assert all(n["status"] in valid_statuses for n in dag["nodes"])
    edges_to_01202 = [e for e in dag["edges"] if e["to"] == "01202N"]
    assert {e["from"] for e in edges_to_01202} == {"00101N", "00102N"}
    assert all(e["fulfilled"] is True for e in edges_to_01202)


def test_t05_personal_preference_sensitivity_and_metrics(test_db_path):
    sid = "FCDS20260001"
    morning_res = optimize_personal_schedule(
        sid,
        preferences=PreferenceProfile(preferred_period="Morning", density="balanced", target_credits=18),
        db_path=test_db_path,
    )
    evening_res = optimize_personal_schedule(
        sid,
        preferences=PreferenceProfile(preferred_period="Evening", density="balanced", target_credits=18),
        db_path=test_db_path,
    )

    m_opt = morning_res["recommended_options"][0]
    e_opt = evening_res["recommended_options"][0]

    m_avg_p = sum(s["period"] for s in m_opt["sessions"]) / len(m_opt["sessions"])
    e_avg_p = sum(s["period"] for s in e_opt["sessions"]) / len(e_opt["sessions"])
    assert m_avg_p < e_avg_p, f"Morning avg period ({m_avg_p:.2f}) should be < Evening ({e_avg_p:.2f})"

    compact_res = optimize_personal_schedule(
        sid,
        preferences=PreferenceProfile(preferred_period="Any", density="compact", target_credits=15),
        db_path=test_db_path,
    )
    spread_res = optimize_personal_schedule(
        sid,
        preferences=PreferenceProfile(preferred_period="Any", density="spread", target_credits=15),
        db_path=test_db_path,
    )
    assert (
        compact_res["recommended_options"][0]["metrics"]["active_days"]
        <= spread_res["recommended_options"][0]["metrics"]["active_days"]
    )

    recalc = compute_schedule_metrics(m_opt["sessions"], preferred_period="Morning")
    assert recalc.unique_courses == m_opt["metrics"]["unique_courses"]
    assert recalc.total_credits == m_opt["metrics"]["total_credits"]
    assert recalc.active_days == m_opt["metrics"]["active_days"]
    assert recalc.total_gap_minutes == m_opt["metrics"]["total_gap_minutes"]
    assert recalc.preference_match_pct == m_opt["metrics"]["preference_match_pct"]


def test_t06_latency_and_graceful_relaxation(api_client):
    t0 = time.perf_counter()
    resp = api_client.post(
        "/api/courses/timetables/recommended-specialized",
        json={
            "student_id": "FCDS20260001",
            "preferences": {
                "preferred_period": "Morning",
                "preferred_days_off": ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"],
                "density": "compact",
                "target_credits": 21,
                "allow_group_mixing": False,
                "excluded_section_ids": [],
            },
        },
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert resp.status_code == 200
    body = resp.json()
    assert elapsed_ms < 1000.0, f"Personal solve took {elapsed_ms:.1f}ms (limit 1000ms)"
    assert len(body["recommended_options"]) >= 1


def test_t07_registration_validation_and_cors(feature_app, writable_db_copy):
    client = TestClient(feature_app)

    r404 = client.post(
        "/api/courses/timetables/apply-recommendation",
        json={"student_id": "FCDS20260001", "section_ids": ["SEC-DOES-NOT-EXIST"]},
    )
    assert r404.status_code == 404

    sim_sec = execute_one(
        "SELECT cs.section_id FROM course_sections cs JOIN courses c ON cs.course_id = c.course_id WHERE c.department_id = '11' LIMIT 1",
        db_path=writable_db_copy,
    )["section_id"]
    r403 = client.post(
        "/api/courses/timetables/apply-recommendation",
        json={"student_id": "FCDS20260001", "section_ids": [sim_sec]},
    )
    assert r403.status_code == 403

    pair = execute_one(
        """
        SELECT ts1.section_id AS s1, ts2.section_id AS s2
        FROM timetable_sessions ts1
        JOIN timetable_sessions ts2 ON ts1.slot_id = ts2.slot_id AND ts1.timetable_id = ts2.timetable_id
        JOIN course_sections cs1 ON ts1.section_id = cs1.section_id
        JOIN course_sections cs2 ON ts2.section_id = cs2.section_id
        JOIN courses c1 ON cs1.course_id = c1.course_id
        JOIN courses c2 ON cs2.course_id = c2.course_id
        WHERE ts1.section_id < ts2.section_id
          AND cs1.course_id != cs2.course_id
          AND c1.department_id != '11' AND c2.department_id != '11'
          AND (cs1.dept_scope = 'SHARED' OR cs1.dept_scope = '10')
          AND (cs2.dept_scope = 'SHARED' OR cs2.dept_scope = '10')
          AND (c1.prerequisite_course_id IS NULL OR c1.prerequisite_course_id = '')
          AND (c2.prerequisite_course_id IS NULL OR c2.prerequisite_course_id = '')
        LIMIT 1
        """,
        db_path=writable_db_copy,
    )
    r400 = client.post(
        "/api/courses/timetables/apply-recommendation",
        json={"student_id": "FCDS20260001", "section_ids": [pair["s1"], pair["s2"]]},
    )
    assert r400.status_code == 400

    held = [
        r["section_id"]
        for r in execute_query(
            "SELECT section_id FROM course_registrations WHERE student_id = 'FCDS20260001' AND status = 'Registered'",
            db_path=writable_db_copy,
        )
    ]
    with get_connection(db_path=writable_db_copy) as conn:
        conn.execute(
            "UPDATE course_sections SET max_capacity = enrolled_count WHERE section_id = ?",
            (held[0],),
        )
        conn.commit()
    r200 = client.post(
        "/api/courses/timetables/apply-recommendation",
        json={"student_id": "FCDS20260001", "section_ids": held},
    )
    assert r200.status_code == 200

    cors_ok = client.get("/health", headers={"Origin": "http://localhost:5175"})
    assert cors_ok.headers.get("access-control-allow-origin") == "http://localhost:5175"
    assert cors_ok.headers.get("access-control-allow-credentials") != "true"
    cors_bad = client.get("/health", headers={"Origin": "http://evil.example"})
    assert cors_bad.headers.get("access-control-allow-origin") is None


def test_t08_concurrency_race_and_counter_integrity(writable_db_copy):
    target_sec = execute_one(
        """
        SELECT cs.section_id, cs.course_id, cs.enrolled_count
        FROM course_sections cs
        JOIN courses c ON cs.course_id = c.course_id
        WHERE c.department_id != '11' AND c.year_level = 1
          AND (c.prerequisite_course_id IS NULL OR c.prerequisite_course_id = '')
          AND cs.dept_scope = 'SHARED'
        LIMIT 1
        """,
        db_path=writable_db_copy,
    )
    sid_target = target_sec["section_id"]

    racers = execute_query(
        """
        SELECT s.student_id, s.year_level
        FROM students s
        WHERE s.department_id = '10' AND s.year_level = 1
          AND s.student_id NOT IN (
              SELECT student_id FROM course_registrations WHERE section_id = ?
          )
        LIMIT 2
        """,
        (sid_target,),
        db_path=writable_db_copy,
    )
    assert len(racers) == 2
    st_a, st_b = racers[0]["student_id"], racers[1]["student_id"]

    with get_connection(db_path=writable_db_copy) as conn:
        conn.execute(
            "UPDATE course_sections SET max_capacity = enrolled_count + 1 WHERE section_id = ?",
            (sid_target,),
        )
        conn.commit()

    barrier = threading.Barrier(2)
    outcomes = []

    def worker(student_id: str):
        barrier.wait()
        try:
            res = apply_student_schedule_atomic(
                student_id=student_id,
                section_ids=[sid_target],
                db_path=writable_db_copy,
            )
            outcomes.append(("OK", res))
        except CapacityConflictError as exc:
            outcomes.append(("CONFLICT", exc.conflict_section_id))

    t1 = threading.Thread(target=worker, args=(st_a,))
    t2 = threading.Thread(target=worker, args=(st_b,))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    ok_results = [o for o in outcomes if o[0] == "OK"]
    conflict_results = [o for o in outcomes if o[0] == "CONFLICT"]
    assert len(ok_results) == 1, f"Expected 1 winner, got {outcomes}"
    assert len(conflict_results) == 1, f"Expected 1 conflict, got {outcomes}"
    assert conflict_results[0][1] == sid_target

    row = execute_one(
        """
        SELECT cs.enrolled_count,
               (SELECT COUNT(*) FROM course_registrations cr WHERE cr.section_id = cs.section_id AND cr.status = 'Registered') AS actual
        FROM course_sections cs WHERE cs.section_id = ?
        """,
        (sid_target,),
        db_path=writable_db_copy,
    )
    assert row["enrolled_count"] == row["actual"]

    winner_id = ok_results[0][1]["student_id"]
    enr = execute_one(
        "SELECT semester FROM enrollments WHERE student_id = ? AND course_id = ?",
        (winner_id, target_sec["course_id"]),
        db_path=writable_db_copy,
    )
    assert enr["semester"] == canonical_semester_for_year(1) == "1"


def test_t11_repo_hygiene_and_excel_integrity():
    courses_xlsx = REPO_ROOT / "data" / "courses.xlsx"
    student_xlsx = REPO_ROOT / "data" / "student.xlsx"
    live_db = REPO_ROOT / "data" / "sis_database.db"

    assert _sha256(courses_xlsx) == "ee589a3473563d2a4267e9fb27cbc5b7f9068644c21bdf898810d9ad9c5c48c3"
    assert _sha256(student_xlsx) == "e7075076921f1f61910c3e7b4306d840d407ac091185fc17d652c8ff7d951513"
    assert live_db.exists()
    assert live_db.stat().st_size < 45 * 1024 * 1024


def test_t12_student_directory_all_years_filters_and_pagination(api_client):
    res = api_client.get("/api/students", params={"limit": 50, "offset": 0})
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 5000
    assert body["count"] == 50
    assert {s["year_level"] for s in body["students"]} == {1, 2, 3, 4}

    expected_by_year = {1: 1360, 2: 1280, 3: 1210, 4: 1150}
    total_across_years = 0
    for yr, expected_cnt in expected_by_year.items():
        yr_res = api_client.get("/api/students", params={"year_level": yr, "limit": 50, "offset": 0})
        assert yr_res.status_code == 200
        yr_body = yr_res.json()
        assert yr_body["total"] == expected_cnt
        total_across_years += yr_body["total"]
        ids = [s["student_id"] for s in yr_body["students"]]
        assert all(s["year_level"] == yr for s in yr_body["students"])
        assert ids == sorted(ids)
    assert total_across_years == 5000

    page1 = api_client.get("/api/students", params={"limit": 50, "offset": 0}).json()
    page2 = api_client.get("/api/students", params={"limit": 50, "offset": 50}).json()
    assert len({s["student_id"] for s in page1["students"]} | {s["student_id"] for s in page2["students"]}) == 100

    beyond = api_client.get("/api/students", params={"limit": 50, "offset": 5000}).json()
    assert beyond["students"] == []
    assert beyond["count"] == 0
    assert beyond["total"] == 5000

    honors = api_client.get("/api/students", params={"standing": "honors", "limit": 50}).json()
    assert honors["total"] == 563
    assert all(s["gpa"] >= 3.6 for s in honors["students"])

    at_risk = api_client.get("/api/students", params={"standing": "at_risk", "limit": 100}).json()
    assert at_risk["total"] == 28
    assert all(s["gpa"] < 2.0 for s in at_risk["students"])

    assert api_client.get("/api/students", params={"year_level": 0}).status_code == 422
    assert api_client.get("/api/students", params={"year_level": 5}).status_code == 422
    assert api_client.get("/api/students", params={"standing": "invalid"}).status_code == 422
    assert api_client.get("/api/students", params={"limit": 501}).status_code == 422
