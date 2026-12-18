"""JWT-protected PostgreSQL instructor lecture gateway. No database writes."""
import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request as HttpRequest, urlopen
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from ai_config import AI_SERVICE_URL, AI_SERVICE_KEY_FILE
from auth import get_current_user
from announcements.routes import run
from announcements import service as s

router = APIRouter(prefix='/instructors/me/lectures', tags=['Instructor Lectures'])
MAX_BYTES = 25 * 1024 * 1024
KEY_FILE = AI_SERVICE_KEY_FILE
URL = AI_SERVICE_URL + '/internal/instructor/lecture'


@router.get('/assignments')
def assignments(response: Response, user=Depends(get_current_user)):
    return run(user, 'instructor', lambda c,p: {'assignments': s.assignments(c,p[1])}, response)


def assigned_course(user, response, course_id, timetable_id):
    def work(conn, principal):
        for r in s.assignments(conn, principal[1]):
            if r['course_id'] == course_id and r['timetable_id'] == timetable_id:
                return str(r['course_name'])
        raise HTTPException(403, 'Course is not assigned to this instructor')
    return run(user, 'instructor', work, response)


def forward(course_id, title, filename, data):
    try:
        key = KEY_FILE.read_text(encoding='utf-8').strip()
        if not key:
            raise OSError('Missing internal key')
        req = HttpRequest(URL, data=data, method='POST', headers={
            'Content-Type':'application/pdf', 'X-Service-Key':key,
            'X-Course-Code':quote(course_id,safe=''), 'X-Course-Title':quote(title,safe=''),
            'X-Lecture-Filename':quote(filename,safe='')})
        with urlopen(req, timeout=600) as res:
            result = json.loads(res.read().decode('utf-8'))
        if not isinstance(result, dict) or result.get('course_code') != course_id or not isinstance(result.get('chunks_indexed'),int):
            raise HTTPException(502, 'Invalid AI response')
        return result
    except HTTPError as exc:
        if exc.code in (400, 409, 413):
            try:
                detail = json.loads(exc.read(4096)).get('detail')
            except Exception:
                detail = None
            raise HTTPException(exc.code, detail if isinstance(detail,str) else 'Lecture upload rejected') from exc
        raise HTTPException(503, 'AI indexing unavailable; check port 8002') from exc
    except (OSError, URLError, TimeoutError, ValueError) as exc:
        raise HTTPException(503, 'AI indexing unavailable or timed out; retrying the same PDF will check for duplicates') from exc


@router.post('/upload')
async def upload(request: Request, response: Response,
                 course_id: str = Query(..., min_length=1, max_length=40),
                 timetable_id: str = Query(..., min_length=1, max_length=255),
                 filename: str = Query(..., min_length=1, max_length=150),
                 user=Depends(get_current_user)):
    # Authorize and close the database transaction before receiving/indexing data.
    title = await run_in_threadpool(assigned_course, user, response, course_id, timetable_id)
    if request.headers.get('content-type','').split(';')[0].lower() != 'application/pdf':
        raise HTTPException(415, 'PDF required')
    data = bytearray()
    async for block in request.stream():
        data.extend(block)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, 'PDF exceeds 25 MB')
    if not data.startswith(b'%PDF-'):
        raise HTTPException(400, 'Invalid PDF')
    return await run_in_threadpool(forward, course_id, title, filename, bytes(data))
