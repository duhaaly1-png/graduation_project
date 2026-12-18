"""UniMate: safe staging-to-public migration.

Usage (from Backend directory):
    python integrate_staging.py             # read-only preflight
    python integrate_staging.py --commit    # transactional import

Requires existing database.py exporting SQLAlchemy `engine`.
This intentionally does NOT infer course completion from recorded grades.
"""
import argparse
from sqlalchemy import text
from database import engine

EXPECTED = {'students': 5000, 'courses': 158, 'enrollments': 30000, 'grades': 30000}


def scalar(conn, sql):
    return conn.execute(text(sql)).scalar_one()


def preflight(conn):
    for table, expected in EXPECTED.items():
        actual = scalar(conn, f'SELECT count(*) FROM import_staging.{table}')
        print(f'{table}: {actual:,} (expected {expected:,})')
        if actual != expected:
            raise RuntimeError(f'{table} count mismatch: refusing to proceed')

    checks = {
        'duplicate staged student IDs': '''SELECT count(*) FROM (SELECT student_id FROM import_staging.students GROUP BY student_id HAVING count(*)>1) x''',
        'duplicate staged course IDs': '''SELECT count(*) FROM (SELECT source_course_id FROM import_staging.courses GROUP BY source_course_id HAVING count(*)>1) x''',
        'duplicate staged enrollment keys': '''SELECT count(*) FROM (SELECT student_id,course_id,semester,academic_year FROM import_staging.enrollments GROUP BY 1,2,3,4 HAVING count(*)>1) x''',
        'duplicate staged source enrollment IDs': '''SELECT count(*) FROM (SELECT source_enrollment_id FROM import_staging.enrollments GROUP BY 1 HAVING count(*)>1) x''',
        'duplicate staged grade source IDs': '''SELECT count(*) FROM (SELECT source_enrollment_id FROM import_staging.grades GROUP BY 1 HAVING count(*)>1) x''',
        'student ID collisions': '''SELECT count(*) FROM import_staging.students s JOIN public.students p USING(student_id)''',
        'course ID collisions': '''SELECT count(*) FROM import_staging.courses s JOIN public.courses p ON p.course_id=s.source_course_id''',
        'enrollment key collisions': '''SELECT count(*) FROM import_staging.enrollments s JOIN public.enrollments p ON p.student_id=s.student_id AND p.course_id=s.course_id AND p.semester=s.semester AND p.academic_year=s.academic_year''',
        'unmatched grade-to-enrollment IDs': '''SELECT count(*) FROM import_staging.grades g LEFT JOIN import_staging.enrollments e USING(source_enrollment_id) WHERE e.source_enrollment_id IS NULL''',
        'enrollments without staged students': '''SELECT count(*) FROM import_staging.enrollments e LEFT JOIN import_staging.students s USING(student_id) WHERE s.student_id IS NULL''',
        'enrollments without staged courses': '''SELECT count(*) FROM import_staging.enrollments e LEFT JOIN import_staging.courses c ON c.source_course_id=e.course_id WHERE c.source_course_id IS NULL''',
        'missing required student fields': '''SELECT count(*) FROM import_staging.students WHERE student_id IS NULL OR full_name IS NULL OR faculty IS NULL OR department IS NULL OR academic_year IS NULL OR enrollment_year IS NULL''',
        'missing required course fields': '''SELECT count(*) FROM import_staging.courses WHERE source_course_id IS NULL OR course_name IS NULL OR department IS NULL OR credit_hours IS NULL OR academic_year IS NULL''',
        'missing required enrollment fields': '''SELECT count(*) FROM import_staging.enrollments WHERE source_enrollment_id IS NULL OR student_id IS NULL OR course_id IS NULL OR semester IS NULL OR academic_year IS NULL OR status IS NULL''',
        'missing grade score': '''SELECT count(*) FROM import_staging.grades WHERE source_enrollment_id IS NULL OR total_score IS NULL''',
        'unexpected enrollment status': '''SELECT count(*) FROM import_staging.enrollments WHERE status <> 'Enrolled' ''',
        'unexpected academic period': '''SELECT count(*) FROM import_staging.enrollments WHERE academic_year <> '2026/2027' ''',
        "invalid student faculty classification": """
    SELECT COUNT(*)
    FROM import_staging.students
    WHERE
        (
            department IN (
                'Cyber Security',
                'Data Science and AI',
                'Intelligent Systems'
            )
            AND faculty IS DISTINCT FROM
                'Faculty of Computing and Data Sciences'
        )
        OR
        (
            department = 'Software Industry and Multimedia'
            AND faculty IS DISTINCT FROM 'Faculty of Science'
        )
        OR department IS NULL
        OR department NOT IN (
            'Cyber Security',
            'Data Science and AI',
            'Intelligent Systems',
            'Software Industry and Multimedia'
        )
""",
        'student fields too long': '''SELECT count(*) FROM import_staging.students WHERE length(full_name)>100 OR length(department)>100 OR length(student_id)>30 OR length(faculty)>100''',
        'course names too long': '''SELECT count(*) FROM import_staging.courses WHERE length(course_name)>100 OR length(department)>100 OR length(source_course_id)>10''',
    }
    failed = []
    for label, sql in checks.items():
        count = scalar(conn, sql)
        print(f'{label}: {count}')
        if count:
            failed.append(label)
    # Strictly ensure source enrollment/grade sets match exactly.
    mismatched = scalar(conn, '''SELECT count(*) FROM import_staging.enrollments e LEFT JOIN import_staging.grades g USING(source_enrollment_id) WHERE g.source_enrollment_id IS NULL''')
    print(f'enrollments without staged grades: {mismatched}')
    if mismatched:
        failed.append('enrollments without staged grades')
    if failed:
        raise RuntimeError('Preflight FAILED: ' + ', '.join(failed))
    print('PREFLIGHT PASSED. No public data has been changed.')


def migrate(conn):
    # One transaction. All insertions roll back together on failure.
    students = conn.execute(text('''
        INSERT INTO public.students (student_id,full_name,faculty,department,academic_year,enrollment_year)
        SELECT student_id,full_name,faculty,department,academic_year,enrollment_year
        FROM import_staging.students
    '''))
    print(f'Inserted students: {students.rowcount}')
    courses = conn.execute(text('''
        INSERT INTO public.courses (course_id,course_name,department,credit_hours,academic_year,instructor_id)
        SELECT source_course_id,course_name,department,credit_hours,academic_year,NULL
        FROM import_staging.courses
    '''))
    print(f'Inserted courses: {courses.rowcount}')
    enrollments = conn.execute(text('''
        INSERT INTO public.enrollments (student_id,course_id,semester,academic_year,status)
        SELECT student_id,course_id,semester,academic_year,'Enrolled'
        FROM import_staging.enrollments
    '''))
    print(f'Inserted enrollments: {enrollments.rowcount}')
    # Link via the exact unique composite enrollment key; do not assume generated IDs.
    # Assessment components are unavailable in staging, so leave them NULL.
    grades = conn.execute(text('''
    INSERT INTO public.grades (
        enrollment_id,
        quizzes,
        assignments,
        midterm,
        final_exam,
        source_total_score
    )
    SELECT
        p.enrollment_id,
        NULL,
        NULL,
        NULL,
        NULL,
        g.total_score
    FROM import_staging.grades g
    JOIN import_staging.enrollments e
      ON e.source_enrollment_id = g.source_enrollment_id
    JOIN public.enrollments p
      ON p.student_id = e.student_id
     AND p.course_id = e.course_id
     AND p.semester = e.semester
     AND p.academic_year = e.academic_year
'''))
    print(f'Inserted grades: {grades.rowcount}')
    for label, result, expected in [('students',students,5000),('courses',courses,158),('enrollments',enrollments,30000),('grades',grades,30000)]:
        if result.rowcount != expected:
            raise RuntimeError(f'{label}: expected {expected} inserts, got {result.rowcount}; rolling back')
    print('All insert counts verified within transaction.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', action='store_true', help='Perform the migration in one transaction')
    args = parser.parse_args()
    if args.commit:
        with engine.begin() as conn:
            preflight(conn)
            migrate(conn)
        print('SUCCESS: public migration committed. Imported enrollment statuses remain Enrolled.')
    else:
        with engine.connect() as conn:
            preflight(conn)
        print('DRY RUN ONLY. To import after review, run: python integrate_staging.py --commit')


if __name__ == '__main__':
    main()
