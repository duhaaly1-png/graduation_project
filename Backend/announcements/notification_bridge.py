"""A5: transactional course announcement delivery and notification visibility."""
from . import service as s

ACTION = 'announcements'
SOURCE = 'instructor'
PREFIX = 'announcement:v1:'


def source_key(post_id):
    return PREFIX + str(post_id)


def candidate(post):
    # Generic localized messages; the actual instructor content stays in the post.
    # Never pretend to translate an instructor's user-authored announcement.
    return dict(category='course', priority='high' if post['is_important'] else 'normal',
                source_type=SOURCE, source_key=source_key(post['post_id']),
                action_target=ACTION,
                title_en='New course announcement', title_ar='إعلان جديد للمقرر',
                message_en='Your instructor published a course announcement. Open it to read the details.',
                message_ar='نشر أحد مدرسي مقررك إعلانًا جديدًا. افتح الإعلان للاطلاع على التفاصيل.')


def publish(conn, uid, iid, pid):
    """Caller owns the transaction; any failure must propagate and roll it back."""
    from notifications.student_notifications import persist_notifications
    before = s.owner_post(conn, uid, pid, lock=True)
    post = s.transition(conn, uid, iid, pid, 'publish')
    if before['status'] == 'draft' and post['status'] == 'published' and post['notify_students']:
        item = candidate(post)
        for student_id in s.course_recipients(conn, pid):
            persist_notifications(conn, student_id, [item])
    return post


# Shared A4.1 access predicate. A notification does not grant access to a post.
# The string comparison avoids casting potentially malformed stored source keys.
# Existing non-announcement notifications remain unchanged.
VISIBLE_NOTIFICATION = ("(student_notifications.action_target IS DISTINCT FROM 'announcements' OR ("
    "student_notifications.source_type='instructor' AND EXISTS ("
    "SELECT 1 FROM public.announcement_posts p "
    "JOIN smart_timetable.published_timetables pt ON pt.timetable_id=p.timetable_id "
    "WHERE student_notifications.source_key='announcement:v1:' || CAST(p.post_id AS text) AND "
    + s.VISIBLE.replace(':uid', 'student_notifications.student_id') + ")))" )


def with_navigation(row):
    """Add an optional post identifier without exposing internal source keys."""
    item = dict(row)
    key = item.pop('source_key', None)
    if item.get('action_target') == ACTION and item.get('source_type') == SOURCE:
        if isinstance(key, str) and key.startswith(PREFIX):
            suffix = key[len(PREFIX):]
            if suffix.isascii() and suffix.isdecimal() and 0 < len(suffix) <= 19:
                pid = int(suffix)
                if 0 < pid <= 9223372036854775807 and suffix == str(pid):
                    item['action_post_id'] = pid
    return item
