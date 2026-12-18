"""A3: scoped announcement posts. All calls use the caller's transaction."""
from fastapi import HTTPException
from sqlalchemy import text

# Registrations have no term column: exclude sections reused in multiple timetable IDs.
SECTION_SCOPE = '''
    SELECT DISTINCT pt.timetable_id, pt.academic_year, pt.semester,
        cs.section_id, cs.course_id, cs.group_number, cs.section_number,
        cs.instructor_id, c.course_name
    FROM smart_timetable.course_sections cs
    JOIN public.courses c ON c.course_id = cs.course_id
    JOIN smart_timetable.timetable_sessions ts ON ts.section_id = cs.section_id
    JOIN smart_timetable.published_timetables pt ON pt.timetable_id = ts.timetable_id
    WHERE lower(trim(pt.status)) = 'published'
      AND NOT EXISTS (SELECT 1 FROM smart_timetable.timetable_sessions other
          WHERE other.section_id = cs.section_id AND other.timetable_id <> pt.timetable_id)
'''


def rows(conn, sql, **params):
    return [dict(r) for r in conn.execute(text(sql), params).mappings().all()]


def one(conn, sql, **params):
    result = conn.execute(text(sql), params).mappings().first()
    return dict(result) if result is not None else None


def authorize(conn, user, role):
    if not isinstance(user, dict):
        raise HTTPException(401, 'Invalid authentication credentials')
    uid = user.get('user_id') or user.get('sub')
    if not uid or not user.get('role'):
        raise HTTPException(401, 'Invalid authentication credentials')
    if user['role'] != role:
        raise HTTPException(403, 'Access denied')
    account = one(conn, '''SELECT role FROM public.user_accounts
        WHERE user_id=:uid AND is_active=TRUE''', uid=uid)
    if not account or account['role'] != role:
        raise HTTPException(401, 'Inactive or invalid account')
    if role == 'instructor':
        mapping = one(conn, '''SELECT instructor_id FROM public.announcement_instructor_accounts
            WHERE user_id=:uid AND is_enabled=TRUE''', uid=uid)
        if not mapping:
            raise HTTPException(403, 'Instructor publishing access unavailable')
        return uid, mapping['instructor_id']
    if not one(conn, 'SELECT student_id FROM public.students WHERE student_id=:uid', uid=uid):
        raise HTTPException(403, 'Student identity unavailable')
    return uid


def assignments(conn, instructor_id):
    return rows(conn, 'SELECT * FROM (' + SECTION_SCOPE + ''') scope
        WHERE instructor_id=:iid ORDER BY timetable_id, course_id, group_number, section_id''', iid=instructor_id)


def validate_audience(conn, instructor_id, timetable_id, course_id, section_ids):
    if not section_ids or len(set(section_ids)) != len(section_ids):
        raise HTTPException(422, 'Select distinct authorized sections')
    permitted = {r['section_id'] for r in assignments(conn, instructor_id)
                 if r['timetable_id'] == timetable_id and r['course_id'] == course_id}
    if not set(section_ids).issubset(permitted):
        raise HTTPException(403, 'Section, course or timetable is not authorized')


def course_assignment_sections(conn, instructor_id, timetable_id, course_id):
    sections = sorted({r['section_id'] for r in assignments(conn, instructor_id)
                       if r['timetable_id'] == timetable_id and r['course_id'] == course_id})
    if not sections:
        raise HTTPException(403, 'Course or timetable is not authorized')
    return sections


POST_FIELDS = '''p.post_id, p.author_user_id, p.course_id, c.course_name,
    p.timetable_id, pt.academic_year, pt.semester, i.instructor_name AS author_name,
    p.title, p.content, p.status, p.is_important, p.is_pinned, p.notify_students,
    p.created_at, p.updated_at, p.published_at, p.withdrawn_at'''
POST_FROM = ''' FROM public.announcement_posts p
    JOIN public.courses c ON c.course_id=p.course_id
    JOIN smart_timetable.published_timetables pt ON pt.timetable_id=p.timetable_id
    JOIN public.announcement_instructor_accounts m ON m.user_id=p.author_user_id
    JOIN smart_timetable.instructors i ON i.instructor_id=m.instructor_id '''


def owner_post(conn, uid, pid, lock=False):
    if lock:
        locked = one(conn, '''SELECT post_id FROM public.announcement_posts
            WHERE post_id=:pid AND author_user_id=:uid FOR UPDATE''', pid=pid, uid=uid)
        if not locked:
            raise HTTPException(404, 'Post not found')
    post = one(conn, 'SELECT ' + POST_FIELDS + POST_FROM +
               ' WHERE p.post_id=:pid AND p.author_user_id=:uid', pid=pid, uid=uid)
    if not post:
        raise HTTPException(404, 'Post not found')
    post['section_ids'] = [r['section_id'] for r in rows(conn, '''SELECT section_id
        FROM public.announcement_audiences WHERE post_id=:pid ORDER BY section_id''', pid=pid)]
    return post


def instructor_posts(conn, uid, limit, offset):
    return rows(conn, 'SELECT ' + POST_FIELDS + POST_FROM + ''' WHERE p.author_user_id=:uid
        ORDER BY p.created_at DESC, p.post_id DESC LIMIT :limit OFFSET :offset''', uid=uid, limit=limit, offset=offset)


def create_post(conn, uid, iid, data):
    # Legacy clients may supply sections; validate them but never use them to restrict readers.
    if data.get('section_ids') is not None:
        validate_audience(conn, iid, data['timetable_id'], data['course_id'], data['section_ids'])
    sections = course_assignment_sections(conn, iid, data['timetable_id'], data['course_id'])
    # Store authorized teaching sections for compatibility/audit, not as the student audience.
    post = one(conn, '''INSERT INTO public.announcement_posts
        (author_user_id, course_id, timetable_id, title, content, is_important, is_pinned, notify_students)
        VALUES (:uid,:course_id,:timetable_id,:title,:content,:is_important,:is_pinned,:notify_students)
        RETURNING post_id''', uid=uid, **{k:v for k,v in data.items() if k!='section_ids'})
    for sid in sections:
        conn.execute(text('INSERT INTO public.announcement_audiences(post_id,section_id) VALUES (:pid,:sid)'),
                     {'pid':post['post_id'], 'sid':sid})
    return owner_post(conn, uid, post['post_id'])


def edit_post(conn, uid, iid, pid, data):
    post = owner_post(conn, uid, pid, lock=True)
    if post['status'] == 'withdrawn':
        raise HTTPException(409, 'Withdrawn posts cannot be edited')
    course_assignment_sections(conn, iid, post['timetable_id'], post['course_id'])
    allowed = {'title','content','is_important','is_pinned','notify_students'}
    if not data or not set(data).issubset(allowed) or any(v is None for v in data.values()):
        raise HTTPException(422, 'Invalid update fields')
    # Only fixed allow-listed column names can enter SQL.
    sets = ', '.join(f'{key}=:{key}' for key in sorted(data))
    conn.execute(text('UPDATE public.announcement_posts SET '+sets+
        ', updated_at=CURRENT_TIMESTAMP WHERE post_id=:pid AND author_user_id=:uid'), dict(data,pid=pid,uid=uid))
    return owner_post(conn, uid, pid)


def transition(conn, uid, iid, pid, action):
    post = owner_post(conn, uid, pid, lock=True)
    if action == 'publish':
        if post['status'] == 'published':
            return post
        if post['status'] != 'draft':
            raise HTTPException(409, 'Only drafts can be published')
        course_assignment_sections(conn, iid, post['timetable_id'], post['course_id'])
        update = "status='published', published_at=CURRENT_TIMESTAMP"
    elif action == 'withdraw':
        if post['status'] == 'withdrawn':
            return post
        if post['status'] != 'published':
            raise HTTPException(409, 'Only published posts can be withdrawn')
        update = "status='withdrawn', withdrawn_at=CURRENT_TIMESTAMP, is_pinned=FALSE"
    else:
        raise ValueError('Invalid transition')
    conn.execute(text('UPDATE public.announcement_posts SET '+update+
        ', updated_at=CURRENT_TIMESTAMP WHERE post_id=:pid AND author_user_id=:uid'), {'pid':pid,'uid':uid})
    return owner_post(conn, uid, pid)


# A4.1: academic enrollments are authoritative. Timetable sections authorize teaching,
# not reading. Normalize the verified academic-year formats and Fall semester convention.
# Numeric Spring/summer mappings are deliberately NOT inferred from Fall data.
ENROLLMENT_YEAR = "replace(trim(CAST(e.academic_year AS text)), '/', '-')"
TIMETABLE_YEAR = "replace(trim(CAST(pt.academic_year AS text)), '/', '-')"
ENROLLMENT_TERM = "replace(lower(trim(CAST(e.semester AS text))), ' ', '')"
TIMETABLE_TERM = "replace(lower(trim(CAST(pt.semester AS text))), ' ', '')"
FALL_TERM = "('fall' || substr(" + TIMETABLE_YEAR + ", 1, 4))"
# Explicit labels also match directly. Numeric 1/3/5/7 are verified Fall labels.
# Only the known Fall mapping is used; no cross-period match on course alone.
ENROLLED = f"""e.course_id=p.course_id AND e.status='Enrolled'
    AND {ENROLLMENT_YEAR}={TIMETABLE_YEAR}
    AND (({TIMETABLE_TERM} IN ('fall', {FALL_TERM})
          AND {ENROLLMENT_TERM} IN ('fall', {FALL_TERM}, '1', '3', '5', '7'))
         OR ({TIMETABLE_TERM} NOT IN ('fall', {FALL_TERM})
             AND {ENROLLMENT_TERM}={TIMETABLE_TERM}
             AND {TIMETABLE_TERM} IN ('spring', 'summer', 'winter',
                 'spring' || substr({TIMETABLE_YEAR}, 6, 4),
                 'summer' || substr({TIMETABLE_YEAR}, 6, 4),
                 'winter' || substr({TIMETABLE_YEAR}, 6, 4))))"""
PUBLISHED = "p.status='published' AND lower(trim(pt.status))='published'"
VISIBLE = PUBLISHED + " AND EXISTS (SELECT 1 FROM public.enrollments e WHERE " + ENROLLED + " AND e.student_id=:uid)"


def course_recipients(conn, pid):
    """Distinct eligible student identities for a published post (also reused by A5)."""
    return [r['student_id'] for r in rows(conn, """SELECT DISTINCT e.student_id
        FROM public.announcement_posts p
        JOIN smart_timetable.published_timetables pt ON pt.timetable_id=p.timetable_id
        JOIN public.enrollments e ON """ + ENROLLED + """
        JOIN public.students st ON st.student_id=e.student_id
        WHERE p.post_id=:pid AND """ + PUBLISHED + ' ORDER BY e.student_id', pid=pid)]


def enrollment_candidates(conn, course_id, timetable_id):
    """Same eligibility for a course before its announcement is published."""
    return [r['student_id'] for r in rows(conn, """SELECT DISTINCT e.student_id
        FROM public.courses p JOIN smart_timetable.published_timetables pt ON TRUE
        JOIN public.enrollments e ON """ + ENROLLED + """
        JOIN public.students st ON st.student_id=e.student_id
        WHERE p.course_id=:cid AND pt.timetable_id=:tid
          AND lower(trim(pt.status))='published' ORDER BY e.student_id""", cid=course_id,tid=timetable_id)]


def student_feed(conn, uid, limit, offset, course_id=None, important=False, search=None):
    return rows(conn, 'SELECT '+POST_FIELDS+POST_FROM+' WHERE '+VISIBLE+'''
        AND (:course_id IS NULL OR p.course_id=:course_id)
        AND (NOT :important OR p.is_important)
        AND (:search IS NULL OR strpos(lower(p.title || ' ' || p.content), lower(:search)) > 0)
        ORDER BY p.is_pinned DESC, p.published_at DESC, p.post_id DESC
        LIMIT :limit OFFSET :offset'''.replace(':course_id IS NULL','CAST(:course_id AS text) IS NULL').replace(':search IS NULL','CAST(:search AS text) IS NULL'),
        uid=uid,limit=limit,offset=offset,course_id=course_id,important=important,search=search)


def student_post(conn, uid, pid):
    post = one(conn, 'SELECT '+POST_FIELDS+POST_FROM+' WHERE '+VISIBLE+' AND p.post_id=:pid', uid=uid,pid=pid)
    if not post:
        raise HTTPException(404, 'Post not found')
    return post
