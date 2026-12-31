"""Bounded attachment storage. No filesystem path or remote URL fetching."""
from urllib.parse import urlsplit, quote
from fastapi import HTTPException
from sqlalchemy import text
from . import service as s
MAX_BYTES=10*1024*1024
MAX_FILES=5
MAX_TOTAL=25*1024*1024
TYPES={'image/png':('image','.png'),'image/jpeg':('image','.jpg'),'application/pdf':('document','.pdf')}
META='attachment_id,post_id,attachment_type,file_name,mime_type,external_url,octet_length(file_data) AS size_bytes,created_at'


def filename(name):
    if not isinstance(name,str) or not name.strip() or len(name)>255 or any(ord(ch)<32 or ord(ch)==127 or ch in '/\\' for ch in name):
        raise HTTPException(422,'Invalid attachment name')
    return name.strip()


def validate_file(name,mime,data):
    name=filename(name)
    if not data or len(data)>MAX_BYTES: raise HTTPException(413,'File must be 1 byte to 10 MB')
    if mime not in TYPES: raise HTTPException(415,'Only PNG, JPEG and PDF are supported')
    valid=(mime=='image/png' and data.startswith(b'\x89PNG\r\n\x1a\n') or mime=='image/jpeg' and data.startswith(b'\xff\xd8\xff') or mime=='application/pdf' and data.startswith(b'%PDF-'))
    if not valid: raise HTTPException(415,'File signature does not match its type')
    suffix=TYPES[mime][1]
    if not name.lower().endswith((suffix,'.jpeg') if mime=='image/jpeg' else (suffix,)):
        raise HTTPException(422,'Filename extension does not match its type')
    return name,TYPES[mime][0]


def validate_link(name,url):
    name=filename(name)
    if not isinstance(url,str) or len(url)>2048 or any(ch.isspace() or ord(ch)<32 or ord(ch)==127 or ch=='\\' for ch in url):
        raise HTTPException(422,'Invalid HTTPS link')
    try:
        parsed=urlsplit(url); host=parsed.hostname; port=parsed.port
        if parsed.scheme.lower()!='https' or not host or parsed.username is not None or parsed.password is not None:
            raise ValueError()
    except ValueError: raise HTTPException(422,'Invalid HTTPS link')
    return name,url


def editable(conn,uid,iid,pid):
    post=s.owner_post(conn,uid,pid,lock=True)
    if post['status']!='draft': raise HTTPException(409,'Attachments can only be changed on drafts')
    s.course_assignment_sections(conn,iid,post['timetable_id'],post['course_id'])


def quota(conn,pid,size):
    r=s.one(conn,'''SELECT COUNT(*) AS n,COALESCE(SUM(octet_length(file_data)),0) AS bytes
        FROM public.announcement_attachments WHERE post_id=:pid''',pid=pid)
    if r['n']>=MAX_FILES or r['bytes']+size>MAX_TOTAL: raise HTTPException(413,'Attachment limit reached')


def add_file(conn,uid,iid,pid,name,mime,data):
    editable(conn,uid,iid,pid); name,kind=validate_file(name,mime,data); quota(conn,pid,len(data))
    return s.one(conn,'''INSERT INTO public.announcement_attachments
        (post_id,attachment_type,file_name,mime_type,file_data) VALUES (:pid,:kind,:name,:mime,:data)
        RETURNING '''+META,pid=pid,kind=kind,name=name,mime=mime,data=data)


def add_link(conn,uid,iid,pid,name,url):
    editable(conn,uid,iid,pid); name,url=validate_link(name,url); quota(conn,pid,0)
    return s.one(conn,'''INSERT INTO public.announcement_attachments
        (post_id,attachment_type,file_name,external_url) VALUES (:pid,'link',:name,:url)
        RETURNING '''+META,pid=pid,name=name,url=url)


def list_attachments(conn,uid,pid,role):
    access(conn,uid,pid,role)
    return s.rows(conn,'SELECT '+META+' FROM public.announcement_attachments WHERE post_id=:pid ORDER BY attachment_id',pid=pid)


def access(conn,uid,pid,role):
    if role=='student': s.student_post(conn,uid,pid)
    elif role=='instructor': s.owner_post(conn,uid,pid)
    else: raise HTTPException(403,'Access denied')


def get_file(conn,uid,pid,aid,role):
    access(conn,uid,pid,role)
    result=s.one(conn,'''SELECT file_name,mime_type,file_data FROM public.announcement_attachments
        WHERE post_id=:pid AND attachment_id=:aid AND attachment_type IN ('image','document')''',pid=pid,aid=aid)
    if not result: raise HTTPException(404,'Attachment not found')
    return result


def remove(conn,uid,iid,pid,aid):
    editable(conn,uid,iid,pid)
    result=s.one(conn,'''DELETE FROM public.announcement_attachments WHERE post_id=:pid AND attachment_id=:aid
        RETURNING attachment_id''',pid=pid,aid=aid)
    if not result: raise HTTPException(404,'Attachment not found')
    return {'deleted':True}


def download_headers(name,mime):
    # Force documents to download; allow only supported image MIME types inline.
    mode='inline' if mime in ('image/png','image/jpeg') else 'attachment'
    return {'Content-Disposition':mode+"; filename*=UTF-8''"+quote(name,safe=''),
        'X-Content-Type-Options':'nosniff','Cache-Control':'no-store','Content-Security-Policy':"default-src 'none'; sandbox"}
