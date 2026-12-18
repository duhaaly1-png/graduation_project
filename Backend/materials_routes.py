"""Read-only student library gateway; permission checked for every request."""
import json
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from fastapi import APIRouter, Depends, HTTPException, Response
from ai_config import AI_SERVICE_URL, AI_SERVICE_KEY_FILE
from auth import get_current_user
from announcements.routes import run
from announcements import service as s

router = APIRouter(prefix='/students/me/materials',tags=['Course Materials'])
KEY = AI_SERVICE_KEY_FILE
BASE = AI_SERVICE_URL + '/internal/materials'
MAX_BYTES = 25*1024*1024
CODE = re.compile(r'[A-Za-z0-9_-]{1,40}')
DIGEST = re.compile(r'[a-f0-9]{64}')


def registered_courses(conn, uid):
    # A4.1 uses public.enrollments, not section registrations, for student visibility.
    # Reuse the verified term/year predicate rather than inventing another mapping.
    return s.rows(conn, "SELECT DISTINCT p.course_id, p.course_name FROM public.courses p "
        + " JOIN (" + s.SECTION_SCOPE + ") scope ON scope.course_id=p.course_id "
        + " JOIN smart_timetable.published_timetables pt ON pt.timetable_id=scope.timetable_id "
        + " JOIN public.enrollments e ON " + s.ENROLLED
        + " WHERE e.student_id=:uid AND lower(trim(pt.status))='published' ORDER BY p.course_name,p.course_id", uid=uid)


def permitted(user,response,code):
    if not CODE.fullmatch(code):
        raise HTTPException(404,'Course not found')
    def work(conn,uid):
        if not any(str(r['course_id'])==code for r in registered_courses(conn,uid)):
            raise HTTPException(403,'You are not registered in this course')
    run(user,'student',work,response)


def fetch(path,pdf=False):
    try:
        key=KEY.read_text(encoding='utf-8').strip()
        if not key: raise OSError('Missing service key')
        with urlopen(Request(BASE+path,headers={'X-Service-Key':key}),timeout=45) as res:
            limit=MAX_BYTES if pdf else 4*1024*1024
            body=res.read(limit+1)
            if len(body)>limit: raise HTTPException(502,'Invalid material response size')
            if pdf:
                if res.headers.get_content_type()!='application/pdf' or not body.startswith(b'%PDF-'):
                    raise HTTPException(502,'Invalid PDF response')
                return body
            result=json.loads(body)
            if not isinstance(result,dict) or not isinstance(result.get('materials'),list):
                raise HTTPException(502,'Invalid material listing')
            return result
    except HTTPError as exc:
        if exc.code in (404,409):
            raise HTTPException(exc.code,'Material unavailable' if exc.code==404 else 'Material temporarily unavailable; retry') from exc
        raise HTTPException(503,'Lecture library unavailable') from exc
    except (OSError,ValueError,URLError) as exc:
        raise HTTPException(503,'Lecture library unavailable') from exc


@router.get('/courses')
def courses(response:Response,user=Depends(get_current_user)):
    return run(user,'student',lambda c,uid:{'courses':registered_courses(c,uid)},response)


@router.get('/{code}')
def materials(code:str,response:Response,user=Depends(get_current_user)):
    permitted(user,response,code)
    return fetch('/'+code)


@router.get('/{code}/{digest}')
def download(code:str,digest:str,response:Response,user=Depends(get_current_user)):
    permitted(user,response,code)
    if not DIGEST.fullmatch(digest): raise HTTPException(404,'Material not found')
    return Response(fetch('/'+code+'/'+digest,pdf=True),media_type='application/pdf',headers={'Cache-Control':'no-store','Content-Disposition':'attachment; filename="lecture.pdf"'})
