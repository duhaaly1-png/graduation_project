"""Read-only academic results. Authorization belongs to the calling API route."""
from collections import defaultdict
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return result if result.is_finite() else None


def _score(value):
    n = _number(value)
    return n if n is not None and 0 <= n <= 100 else None


def _json_number(value):
    return float(value) if value is not None else None


def _round(value):
    return float(value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def _read(connection, sql, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columns = [item[0] for item in cursor.description]
        return [dict(row) if isinstance(row, Mapping) else dict(zip(columns, row))
                for row in cursor.fetchall()]


def _validate_scale(rows):
    bands = []
    for row in rows:
        low, high, points = (_number(row[k]) for k in
                            ('min_percentage', 'max_percentage', 'grade_points'))
        if (low is None or high is None or points is None or
                not 0 <= low < high <= 100 or not 0 <= points <= 4 or
                not row['letter_grade']):
            raise ValueError('Invalid university grading scale')
        bands.append((low, high, points, row))
    bands.sort(key=lambda b: b[0])
    if (not bands or bands[0][0] != 0 or bands[-1][1] != 100 or
            any(a[1] != b[0] for a, b in zip(bands, bands[1:]))):
        raise ValueError('Grading scale has gaps or overlaps')
    return bands


def _grade(score, bands):
    if score is not None:
        for low, high, points, row in bands:
            if low <= score < high or score == high == 100:
                return row['letter_grade'], points, row['equivalent_grade']
    return None, None, None


def _record(row, bands):
    # A populated but invalid imported score is flagged, not silently replaced.
    source = row['source_total_score']
    calculated = row['total_score']
    raw = source if source is not None else calculated
    score = _score(raw)
    letter, points, equivalent = _grade(score, bands)
    credits = _number(row['credit_hours'])
    if credits is not None and credits < 0:
        credits = None
    marks = {}
    for key in ('quizzes', 'assignments', 'midterm', 'final_exam'):
        n = _number(row[key])
        marks[key] = _json_number(n if n is not None and n >= 0 else None)
    return {
        'enrollment_id': row['enrollment_id'],
        'course_code': row['course_id'],
        'course_title': row['course_name'],
        'credit_hours': _json_number(credits),
        'academic_year': row['academic_year'], 'semester': row['semester'],
        'enrollment_status': row['status'],
        **marks,
        'recorded_total_score': _json_number(score),
        'score_source': ('source_total_score' if source is not None else
                         'total_score' if calculated is not None else None),
        'estimated_letter_grade': letter,
        'estimated_grade_points': _json_number(points),
        'estimated_equivalent_grade': equivalent,
        'result_status': ('unverified' if score is not None else
                          'invalid_score' if raw is not None else 'unavailable'),
        'is_official_final_grade': False,
    }


def _summary(records):
    scores = [_number(r['recorded_total_score']) for r in records
              if r['recorded_total_score'] is not None]
    credit_values = [_number(r['credit_hours']) for r in records]
    weighted = Decimal(0)
    scored_credits = Decimal(0)
    for r in records:
        credit, points = _number(r['credit_hours']), _number(r['estimated_grade_points'])
        if credit is not None and credit > 0 and points is not None:
            weighted += credit * points
            scored_credits += credit
    return {
        'course_count': len(records), 'scored_course_count': len(scores),
        'missing_or_invalid_score_count': len(records) - len(scores),
        'total_credit_hours': _json_number(sum(credit_values, Decimal(0)))
            if all(c is not None for c in credit_values) else None,
        'gpa_eligible_credit_hours': float(scored_credits),
        'average_recorded_score': _round(sum(scores) / len(scores)) if scores else None,
        'estimated_gpa': _round(weighted / scored_credits) if scored_credits else None,
        'official_gpa': None,
    }


class SISStudentResults:
    """Caller supplies a DB connection and enforces own-student authorization.

    Use a read-only repeatable-read transaction for a consistent snapshot.
    No commits, mutations, connection ownership, or network calls here.
    """
    def get_results(self, connection, student_id):
        profiles = _read(connection, '''
            SELECT student_id, full_name, faculty, department,
                   academic_year, enrollment_year
            FROM students WHERE student_id = %s
        ''', (student_id,))
        if not profiles:
            raise LookupError('Student not found')
        scale = _validate_scale(_read(connection, '''
            SELECT letter_grade, min_percentage, max_percentage,
                   equivalent_grade, grade_points
            FROM grading_scale ORDER BY min_percentage
        '''))
        rows = _read(connection, '''
            SELECT e.enrollment_id, e.academic_year, e.semester, e.status,
                   c.course_id, c.course_name, c.credit_hours,
                   g.quizzes, g.assignments, g.midterm, g.final_exam,
                   g.total_score, g.source_total_score
            FROM enrollments e
            JOIN courses c ON c.course_id = e.course_id
            LEFT JOIN grades g ON g.enrollment_id = e.enrollment_id
            WHERE e.student_id = %s
            ORDER BY e.academic_year, e.semester, c.course_id, e.enrollment_id
        ''', (student_id,))
        seen = set()
        groups = defaultdict(list)
        records = []
        for row in rows:
            if row['enrollment_id'] in seen:
                raise ValueError('Duplicate grade rows for enrollment')
            seen.add(row['enrollment_id'])
            record = _record(row, scale)
            records.append(record)
            groups[(row['academic_year'], row['semester'])].append(record)
        return {
            'student': profiles[0],
            'result_verification': 'unverified',
            'official_cumulative_gpa': None,
            'notice': 'Recorded scores and estimated grades are not official finalized results.',
            'summary': _summary(records),
            'periods': [
                {'academic_year': year, 'semester': semester,
                 'summary': _summary(items), 'records': items}
                for (year, semester), items in groups.items()
            ],
        }
