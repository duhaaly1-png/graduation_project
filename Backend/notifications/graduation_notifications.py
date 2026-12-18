"""Advisory curriculum alerts, matching the existing graduation-progress endpoint.
No inference of completion from imported scores or enrollment.
"""
from decimal import Decimal, InvalidOperation
import hashlib
import json
from sqlalchemy import text

PROGRAMS = {
    'Cyber Security': 'Cyber Security Program',
    'Data Science and AI': 'Data Science & Artificial Intelligence',
    'Intelligent Systems': 'Intelligent Systems',
}


def number(value, integer=False):
    if value is None or isinstance(value, bool):
        raise ValueError('Invalid curriculum number')
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError('Invalid curriculum number') from exc
    if not d.is_finite() or d < 0 or (integer and d != d.to_integral_value()):
        raise ValueError('Invalid curriculum number')
    return format(d.normalize(), 'f') if d else '0'


def build_graduation_notification(data, student_id):
    if data['student_id'] != student_id:
        raise ValueError('Graduation student mismatch')
    program = data['program']
    if program not in PROGRAMS.values():
        return []
    core_count = number(data['required_core_courses'], True)
    if core_count == '0':
        return []
    core_credits = number(data['required_core_credits'])
    enrolled_count = number(data['enrolled_courses'], True)
    enrolled_credits = number(data['enrolled_credits'])
    snapshot = [program, core_count, core_credits, enrolled_count, enrolled_credits]
    key = 'graduation_requirements:v1:' + hashlib.sha256(json.dumps(snapshot, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()
    return [dict(category='graduation', priority='low', source_type='graduation',
        source_key=key, action_target='graduation_progress',
        title_en='Review your graduation requirements',
        title_ar='راجع متطلبات التخرج',
        message_en=f'Your imported curriculum includes {core_count} required core courses ({core_credits} credit hours). Your enrolled records include {enrolled_count} course enrollments ({enrolled_credits} credit hours). These are not verified completed credits. Official total graduation requirements and completion are not confirmed. Review Graduation Progress.',
        message_ar=f'تتضمن لائحة برنامجك المستوردة {core_count} مقررًا أساسيًا مطلوبًا ({core_credits} ساعة معتمدة). تشمل سجلات التسجيل {enrolled_count} تسجيلًا في المقررات ({enrolled_credits} ساعة معتمدة). لا تمثل هذه الساعات ساعات مجتازة معتمدة. لم يتم تأكيد إجمالي متطلبات التخرج الرسمية أو نسبة الإنجاز. راجع التقدم نحو التخرج.')]


def graduation_notifications(connection, student_id):
    params = {'student_id': student_id}
    student = connection.execute(text('SELECT department FROM public.students WHERE student_id = :student_id'), params).mappings().first()
    if student is None:
        return []
    program = PROGRAMS.get(student['department'])
    if program is None:
        return []
    core = connection.execute(text('''
        SELECT COUNT(*) FILTER (WHERE pc.is_required = TRUE) AS required_core_courses,
               COALESCE(SUM(c.credit_hours) FILTER (WHERE pc.is_required = TRUE), 0) AS required_core_credits
        FROM public.anu_program_courses pc
        JOIN public.anu_courses c ON c.course_code = pc.course_code
        WHERE pc.program_name = :program
    '''), {'program': program}).mappings().one()
    if core['required_core_courses'] == 0:
        return []
    enrolled = connection.execute(text('''
        SELECT COUNT(*) AS enrolled_courses, COALESCE(SUM(c.credit_hours), 0) AS enrolled_credits
        FROM public.enrollments e JOIN public.courses c ON c.course_id = e.course_id
        WHERE e.student_id = :student_id AND e.status = 'Enrolled'
    '''), params).mappings().one()
    return build_graduation_notification({'student_id': student_id, 'program': program, **core, **enrolled}, student_id)
