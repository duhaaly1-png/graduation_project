"""A4: access-controlled post interactions and attachment metadata."""
from fastapi import HTTPException
from sqlalchemy import text
from . import service as s

FIELDS = {'liked': ('is_liked','liked_at'), 'saved': ('is_saved','saved_at'), 'read': ('is_read','read_at')}


def set_interaction(conn, uid, pid, kind, enabled):
    if kind not in FIELDS or type(enabled) is not bool:
        raise HTTPException(422, 'Invalid interaction')
    s.student_post(conn, uid, pid)
    col, stamp = FIELDS[kind]
    # Fixed allow-listed identifiers only. Preserve timestamp on repeated requests.
    conn.execute(text(f'''INSERT INTO public.announcement_interactions
        (post_id,student_id,{col},{stamp})
        VALUES (:pid,:uid,:enabled,CASE WHEN :enabled THEN CURRENT_TIMESTAMP ELSE NULL END)
        ON CONFLICT (post_id,student_id) DO UPDATE SET
        {col}=EXCLUDED.{col},
        {stamp}=CASE WHEN EXCLUDED.{col} THEN COALESCE(announcement_interactions.{stamp},CURRENT_TIMESTAMP) ELSE NULL END,
        updated_at=CURRENT_TIMESTAMP'''), dict(pid=pid,uid=uid,enabled=enabled))
    return enrich(conn, uid, [s.student_post(conn, uid, pid)])[0]


def enrich(conn, uid, posts):
    if not posts:
        return posts
    ids=[p['post_id'] for p in posts]
    states=s.rows(conn, '''SELECT post_id,is_liked,is_saved,is_read,liked_at,saved_at,read_at
        FROM public.announcement_interactions WHERE student_id=:uid AND post_id=ANY(:ids)''',uid=uid,ids=ids)
    counts=s.rows(conn, '''SELECT post_id,COUNT(*) FILTER (WHERE is_liked) AS like_count
        FROM public.announcement_interactions WHERE post_id=ANY(:ids) GROUP BY post_id''',ids=ids)
    attachments=s.rows(conn, '''SELECT attachment_id,post_id,attachment_type,file_name,mime_type,
        external_url,octet_length(file_data) AS size_bytes,created_at
        FROM public.announcement_attachments WHERE post_id=ANY(:ids) ORDER BY attachment_id''',ids=ids)
    by_state={r['post_id']:r for r in states}; by_count={r['post_id']:r['like_count'] for r in counts}
    by_attachment={pid:[] for pid in ids}
    for a in attachments: by_attachment[a['post_id']].append(a)
    for p in posts:
        pid=p['post_id']; state=by_state.get(pid,{})
        p.update({k:state.get(k,False) for k in ('is_liked','is_saved','is_read')})
        p.update({k:state.get(k) for k in ('liked_at','saved_at','read_at')})
        p['like_count']=by_count.get(pid,0); p['attachments']=by_attachment[pid]
    return posts


def feed(conn, uid, limit, offset, course_id=None, important=False, search=None, saved=False, unread=False):
    posts=s.rows(conn,'SELECT '+s.POST_FIELDS+s.POST_FROM+' WHERE '+s.VISIBLE+'''
        AND (CAST(:course_id AS text) IS NULL OR p.course_id=:course_id)
        AND (NOT :important OR p.is_important)
        AND (CAST(:search AS text) IS NULL OR strpos(lower(p.title || ' ' || p.content),lower(:search))>0)
        AND (NOT :saved OR EXISTS (SELECT 1 FROM public.announcement_interactions x
            WHERE x.post_id=p.post_id AND x.student_id=:uid AND x.is_saved))
        AND (NOT :unread OR NOT EXISTS (SELECT 1 FROM public.announcement_interactions x
            WHERE x.post_id=p.post_id AND x.student_id=:uid AND x.is_read))
        ORDER BY p.is_pinned DESC,p.published_at DESC,p.post_id DESC LIMIT :limit OFFSET :offset''',
        uid=uid,limit=limit,offset=offset,course_id=course_id,important=important,search=search,saved=saved,unread=unread)
    return enrich(conn,uid,posts)


def statistics(conn, uid, pid):
    s.owner_post(conn,uid,pid)
    return s.one(conn, '''SELECT COUNT(*) FILTER (WHERE is_liked) AS like_count,
        COUNT(*) FILTER (WHERE is_saved) AS save_count,
        COUNT(*) FILTER (WHERE is_read) AS read_count
        FROM public.announcement_interactions WHERE post_id=:pid''',pid=pid)
