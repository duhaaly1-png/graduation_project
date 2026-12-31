"""Student-specific timetable availability alerts. No dated reminders."""
import hashlib
import json
from sqlalchemy import text

# Select latest published dataset, consistent with the existing timetable solver.
# Audit is checked after selecting the latest, not by falling back to older data.
PUBLISHED = text('''
    SELECT timetable_id, academic_year, semester, constraint_audit_passed
    FROM smart_timetable.published_timetables
    WHERE status = 'Published'
    ORDER BY published_at DESC NULLS LAST, timetable_id DESC
    LIMIT 1
''')
SESSIONS = text('''
    SELECT DISTINCT cs.course_id, ts.session_type, ts.slot_id, ts.room_id,
           ts.instructor_id, sl.day_of_week, sl.start_time, sl.end_time
    FROM smart_timetable.course_registrations cr
    JOIN smart_timetable.course_sections cs ON cs.section_id = cr.section_id
    JOIN smart_timetable.timetable_sessions ts ON ts.section_id = cs.section_id
    JOIN smart_timetable.time_slots sl ON sl.slot_id = ts.slot_id
    WHERE cr.student_id = :student_id AND cr.status = 'Registered'
      AND ts.timetable_id = :timetable_id
''')
FIELDS = ('course_id', 'session_type', 'slot_id', 'room_id', 'instructor_id',
          'day_of_week', 'start_time', 'end_time')


def build_timetable_notification(published, sessions):
    if not published or published.get('constraint_audit_passed') != 1:
        return []
    timetable_id, year, semester = (published.get(k) for k in ('timetable_id', 'academic_year', 'semester'))
    if not all(isinstance(v, str) and v.strip() for v in (timetable_id, year, semester)):
        return []
    # Duplicate physical sessions (e.g. shared lectures) are counted only once.
    # Sort encoded rows for stable keys, including nullable instructor/type.
    snapshot = sorted({json.dumps([row.get(k) for k in FIELDS], ensure_ascii=False,
                                  separators=(',', ':')) for row in sessions})
    if not snapshot:
        return []
    raw = json.dumps([timetable_id, year, semester, snapshot], ensure_ascii=False,
                     separators=(',', ':'))
    key = 'registered_timetable:v1:' + hashlib.sha256(raw.encode('utf-8')).hexdigest()
    return [dict(category='schedule', priority='normal', source_type='timetable',
                 source_key=key, action_target='smart_timetable',
                 title_en='Your academic timetable is available',
                 title_ar='جدولك الدراسي متاح',
                 message_en=f'Academic year {year}, {semester}: scheduled sessions are available for your registered classes. Review your weekly timetable in UniMate.',
                 message_ar=f'العام الدراسي {year}، {semester}: تتوفر جلسات دراسية مجدولة للمقررات المسجلة لديك. راجع جدولك الأسبوعي في UniMate.')]


def timetable_notifications(connection, student_id):
    published = connection.execute(PUBLISHED).mappings().first()
    if not published or published['constraint_audit_passed'] != 1:
        return []
    sessions = connection.execute(SESSIONS, {'student_id': student_id,
                                            'timetable_id': published['timetable_id']}).mappings().all()
    return build_timetable_notification(published, sessions)
