from sqlalchemy import text
from database import engine
from recommender import SISCourseRecommender


CASES = [
    # Cyber Security
    ('FCDS20260371', 'Cyber Security Program', 1),
    ('FCDS20250349', 'Cyber Security Program', 2),
    ('FCDS20240331', 'Cyber Security Program', 3),
    ('FCDS20230313', 'Cyber Security Program', 4),

    # Data Science and AI
    ('FCDS20260001', 'Data Science & Artificial Intelligence', 1),
    ('FCDS20250001', 'Data Science & Artificial Intelligence', 2),
    ('FCDS20240001', 'Data Science & Artificial Intelligence', 3),
    ('FCDS20230001', 'Data Science & Artificial Intelligence', 4),

    # Intelligent Systems
    ('FCDS20261051', 'Intelligent Systems', 1),
    ('FCDS20250989', 'Intelligent Systems', 2),
    ('FCDS20240936', 'Intelligent Systems', 3),
    ('FCDS20230888', 'Intelligent Systems', 4),

    # Unsupported curriculum
    ('FCDS20260721', None, 1),
    ('FCDS20250679', None, 2),
    ('FCDS20240643', None, 3),
    ('FCDS20230611', None, 4),

    # Legacy compatibility tests
    ('2305001', 'Data Science & Artificial Intelligence', 3),
    ('2305002', 'Intelligent Systems', 3),
    ('2305003', 'Cyber Security Program', 4),
    ('2305004', 'Data Science & Artificial Intelligence', 3),
    ('2305005', 'Intelligent Systems', 1),
]

EXPECTED_LEGACY_MAPPINGS = {
    '2305001': {'00305N', '01401N'},
    '2305002': {'01305N'},
    '2305003': {'02304N'},
    '2305004': {'00305N', '01401N'},
    '2305005': {'00109N'},
}



def check(condition, message):
    if not condition:
        raise AssertionError(message)


def run_case(student_id, program, year):
    with engine.connect() as conn:
        with conn.begin():
            conn.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
            rec = SISCourseRecommender()
            if program is None:
                try:
                    rec.recommend(conn, student_id, 6)
                except ValueError as exc:
                    check(str(exc) == 'Student curriculum is not mapped', 'Unexpected error: ' + str(exc))
                    return 'Unsupported curriculum correctly rejected'
                raise AssertionError('Unsupported curriculum was accepted')

            params = {'id': student_id, 'program': program}
            curriculum = set(conn.execute(text('SELECT course_code FROM anu_program_courses WHERE program_name = :program'), params).scalars())
            enrolled = set(conn.execute(text("SELECT course_id FROM enrollments WHERE student_id = :id AND status = 'Enrolled'"), params).scalars())
            
            mapped = set(conn.execute(text("""
                SELECT m.official_course_code
                FROM enrollments e
                JOIN course_code_mapping m
                    ON m.old_course_code = e.course_id
                WHERE e.student_id = :id
                  AND e.status = 'Enrolled'
                  AND m.mapping_status = 'Verified'
                  AND m.official_course_code IS NOT NULL
            """), params).scalars())

            if student_id in EXPECTED_LEGACY_MAPPINGS:
                check(
                    mapped == EXPECTED_LEGACY_MAPPINGS[student_id],
                    'Unexpected legacy mappings: ' + str(mapped)
                )

            
            passed = set(conn.execute(text("""
                SELECT COALESCE(
                    m.official_course_code,
                    e.course_id
                )
                FROM enrollments e
                JOIN grades g
                    ON g.enrollment_id = e.enrollment_id
                LEFT JOIN course_code_mapping m
                    ON m.old_course_code = e.course_id
                    AND m.mapping_status = 'Verified'
                WHERE e.student_id = :id
                  AND e.status = 'Completed'
                  AND g.total_score >= (
                      SELECT MIN(min_percentage)
                      FROM grading_scale
                      WHERE grade_points > 0
                  )
            """), params).scalars())

            baseline = None
            for limit in (20, 6, 3, 1):
                result = rec.recommend(conn, student_id, limit)
                rows = result['recommendations']
                ids = [r['course_id'] for r in rows]
                check(result['student_id'] == student_id, 'Wrong student')
                check(result['program'] == program, 'Wrong program')
                check(result['academic_year'] == year, 'Wrong year')
                check(len(rows) == min(limit, result['eligible_courses']), 'Incorrect limit')
                check(len(ids) == len(set(ids)), 'Duplicate courses')
                check(set(ids) <= curriculum, 'Course outside curriculum')
                check(not set(ids) & enrolled, 'Currently enrolled course recommended')
                check(not set(ids) & mapped, 'Mapped enrollment recommended: ' + str(set(ids) & mapped))
                check(not set(ids) & passed, 'Passed course recommended')
                check(all(r['academic_year'] <= year for r in rows), 'Future-year course recommended')
                check(all(set(r['prerequisites']) <= passed for r in rows), 'Unmet prerequisite')
                check(rows == sorted(rows, key=lambda r: (-r['score'], r['course_id'])), 'Incorrect ranking')
                if baseline is None:
                    baseline = result
                else:
                    check(result['eligible_courses'] == baseline['eligible_courses'], 'Eligible count changed')
                    check(rows == baseline['recommendations'][:limit], 'Top N results inconsistent')
            return f"Eligible={baseline['eligible_courses']}; Top 6={min(6, baseline['eligible_courses'])}; limits 1/3/6/20 checked"


def main():
    failures = 0
    for student_id, program, year in CASES:
        try:
            message = run_case(student_id, program, year)
            print(f'PASS | {student_id} | Year {year} | {message}')
        except Exception as exc:
            failures += 1
            print(f'FAIL | {student_id} | Year {year} | {type(exc).__name__}: {exc}')
    print(f'\nSUMMARY: {len(CASES)-failures}/{len(CASES)} passed; {failures} failed')
    return int(failures > 0)


if __name__ == '__main__':
    raise SystemExit(main())
