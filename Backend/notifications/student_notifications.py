"""UniMate notification rules and PostgreSQL persistence.
Authorization and transaction ownership belong to the API router.
"""
import hashlib
import json
from decimal import Decimal, InvalidOperation
from sqlalchemy import text
from announcements.notification_bridge import VISIBLE_NOTIFICATION, with_navigation

STUDY_PRIORITY_THRESHOLD = Decimal('70')
CATEGORIES = frozenset({'academic','results','schedule','recommendation','graduation','assessment','university','course','system'})


def valid_score(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        score = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return score if score.is_finite() and 0 <= score <= 100 else None


def snapshot_key(rule, year, semester, records):
    # Stable across database ordering and equivalent decimal representations.
    scores = sorted((str(r['enrollment_id']), format(s.normalize(), 'f'))
                    for r, s in records)
    raw = json.dumps([rule, str(year), str(semester), scores],
                     ensure_ascii=False, separators=(',', ':'))
    return rule + ':v1:' + hashlib.sha256(raw.encode('utf-8')).hexdigest()


def build_notifications(results):
    """Generate bilingual candidates from the validated Student Results response."""
    candidates = []
    for period in results.get('periods', []):
        year, semester = period['academic_year'], period['semester']
        scored = [(r, valid_score(r.get('recorded_total_score'))) for r in period['records']]
        scored = [(r, s) for r, s in scored if s is not None]
        if not scored:
            continue
        n = len(scored)
        candidates.append(dict(
            category='results', priority='normal', source_type='results',
            source_key=snapshot_key('recorded_results', year, semester, scored),
            title_en='Recorded academic results available',
            title_ar='الدرجات الأكاديمية المسجلة متاحة',
            message_en=f'Academic year {year}, semester {semester}: {n} course record(s) have recorded scores. View your provisional results. These are not officially finalized grades.',
            message_ar=f'العام الدراسي {year}، الفصل {semester}: توجد درجات مسجلة لعدد {n} من المقررات. يمكنك الاطلاع على النتائج المبدئية غير المعتمدة نهائيًا.',
            action_target='results'))
        lower = [(r, s) for r, s in scored if s < STUDY_PRIORITY_THRESHOLD]
        if lower:
            count = len(lower)
            candidates.append(dict(
                category='academic', priority='normal', source_type='analytics',
                source_key=snapshot_key('study_priorities', year, semester, lower),
                title_en='Personalized study priorities',
                title_ar='أولويات المذاكرة الشخصية',
                message_en=f'Academic year {year}, semester {semester}: {count} of your recorded course scores are below 70%. Review your academic performance to identify improvement opportunities. This is an advisory suggestion, not an official academic warning.',
                message_ar=f'العام الدراسي {year}، الفصل {semester}: عدد المقررات التي تقل درجاتها المسجلة عن 70% هو {count}. راجع تحليلات أدائك الأكاديمي لتحديد فرص التحسن. هذه توصية إرشادية وليست إنذارًا أكاديميًا رسميًا.',
                action_target='academic_analytics'))
    return candidates


INSERT_NOTIFICATION = text('''
    INSERT INTO public.student_notifications
      (student_id, category, priority, title_en, title_ar, message_en,
       message_ar, action_target, source_type, source_key)
    VALUES (:student_id, :category, :priority, :title_en, :title_ar,
            :message_en, :message_ar, :action_target, :source_type, :source_key)
    ON CONFLICT (student_id, source_type, source_key) DO NOTHING
    RETURNING notification_id
''')


def persist_notifications(connection, student_id, candidates):
    created = 0
    for candidate in candidates:
        row = connection.execute(INSERT_NOTIFICATION,
                                 {**candidate, 'student_id': student_id}).first()
        created += int(row is not None)
    return created


def notification_counts(connection, student_id):
    return dict(connection.execute(text('''
        SELECT COUNT(*) AS total_count,
               COUNT(*) FILTER (WHERE NOT is_read) AS unread_count,
               COUNT(*) FILTER (WHERE is_read) AS read_count
        FROM public.student_notifications WHERE student_id = :student_id
        AND ''' + VISIBLE_NOTIFICATION), {'student_id': student_id}).mappings().one())


def list_notifications(connection, student_id, status='all', category=None,
                       limit=50, offset=0):
    # Only fixed SQL fragments are interpolated; every value is bound.
    clauses = ['student_id = :student_id', VISIBLE_NOTIFICATION]
    params = {'student_id': student_id, 'limit': limit, 'offset': offset}
    if status == 'unread':
        clauses.append('NOT is_read')
    elif status == 'read':
        clauses.append('is_read')
    if category is not None:
        if category not in CATEGORIES:
            raise ValueError('Unknown notification category')
        clauses.append('category = :category')
        params['category'] = category
    where = ' AND '.join(clauses)
    count = connection.execute(text('SELECT COUNT(*) FROM public.student_notifications WHERE ' + where), params).scalar_one()
    rows = connection.execute(text('''
        SELECT notification_id, category, priority, title_en, title_ar,
               message_en, message_ar, action_target, source_type, source_key,
               is_read, created_at, read_at
        FROM public.student_notifications WHERE ''' + where + '''
        ORDER BY created_at DESC, notification_id DESC
        LIMIT :limit OFFSET :offset
    '''), params).mappings().all()
    return {**notification_counts(connection, student_id),
            'filtered_count': count, 'limit': limit, 'offset': offset,
            'notifications': [with_navigation(row) for row in rows]}


def mark_read(connection, student_id, notification_id):
    # COALESCE preserves the original read timestamp on repeated requests.
    row = connection.execute(text('''
        UPDATE public.student_notifications
        SET is_read = TRUE, read_at = COALESCE(read_at, CURRENT_TIMESTAMP)
        WHERE student_id = :student_id AND notification_id = :notification_id
          AND ''' + VISIBLE_NOTIFICATION + '''
        RETURNING notification_id, is_read, read_at
    '''), {'student_id': student_id, 'notification_id': notification_id}).mappings().first()
    return dict(row) if row is not None else None


def mark_all_read(connection, student_id):
    result = connection.execute(text('''
        UPDATE public.student_notifications
        SET is_read = TRUE, read_at = CURRENT_TIMESTAMP
        WHERE student_id = :student_id AND NOT is_read
          AND ''' + VISIBLE_NOTIFICATION), {'student_id': student_id})
    return result.rowcount
