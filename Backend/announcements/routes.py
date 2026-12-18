"""Authenticated announcement API. A4 interactions and A5 notifications are separate."""
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, StrictBool, constr
from sqlalchemy import text
from auth import get_current_user
from database import engine
from . import service as s
from . import interactions as extras
from . import notification_bridge as notifications

router = APIRouter(tags=['Announcements'])
log = logging.getLogger(__name__)
Title = constr(strip_whitespace=True, min_length=1, max_length=200)
Content = constr(strip_whitespace=True, min_length=1, max_length=20000)
Identifier = constr(strip_whitespace=True, min_length=1, max_length=255)

class StrictModel(BaseModel):
    class Config:
        extra = 'forbid'

class CreatePost(StrictModel):
    timetable_id: Identifier
    course_id: Identifier
    section_ids: Optional[list[Identifier]] = Field(default=None, min_length=1, max_length=888)
    title: Title
    content: Content
    is_important: StrictBool = False
    is_pinned: StrictBool = False
    notify_students: StrictBool = True

class EditPost(StrictModel):
    title: Optional[Title] = None
    content: Optional[Content] = None
    is_important: Optional[StrictBool] = None
    is_pinned: Optional[StrictBool] = None
    notify_students: Optional[StrictBool] = None


def run(user, role, work, response, write=False):
    response.headers['Cache-Control'] = 'no-store'
    try:
        with engine.begin() as conn:
            conn.execute(text('SET TRANSACTION ISOLATION LEVEL SERIALIZABLE' if write else
                              'SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
            principal = s.authorize(conn, user, role)
            return work(conn, principal)
    except HTTPException:
        raise
    except Exception as exc:
        log.exception('Announcement operation failed')
        raise HTTPException(503, 'Announcement service unavailable; retry') from exc

@router.get('/instructors/me/announcements/assignments')
def assignments(response: Response, user=Depends(get_current_user)):
    return run(user,'instructor',lambda c,p:{'assignments':s.assignments(c,p[1])},response)

@router.get('/instructors/me/announcements')
def instructor_feed(response: Response, limit:int=Query(30,ge=1,le=100), offset:int=Query(0,ge=0), user=Depends(get_current_user)):
    return run(user,'instructor',lambda c,p:{'posts':s.instructor_posts(c,p[0],limit,offset)},response)

@router.post('/instructors/me/announcements', status_code=201)
def create(body:CreatePost,response:Response,user=Depends(get_current_user)):
    return run(user,'instructor',lambda c,p:s.create_post(c,*p,body.model_dump()),response,True)

@router.get('/instructors/me/announcements/{post_id}')
def detail(post_id:int,response:Response,user=Depends(get_current_user)):
    return run(user,'instructor',lambda c,p:s.owner_post(c,p[0],post_id),response)

@router.patch('/instructors/me/announcements/{post_id}')
def edit(post_id:int,body:EditPost,response:Response,user=Depends(get_current_user)):
    return run(user,'instructor',lambda c,p:s.edit_post(c,*p,post_id,body.model_dump(exclude_unset=True)),response,True)

@router.post('/instructors/me/announcements/{post_id}/publish')
def publish(post_id:int,response:Response,user=Depends(get_current_user)):
    return run(user,'instructor',lambda c,p:notifications.publish(c,*p,post_id),response,True)

@router.post('/instructors/me/announcements/{post_id}/withdraw')
def withdraw(post_id:int,response:Response,user=Depends(get_current_user)):
    return run(user,'instructor',lambda c,p:s.transition(c,*p,post_id,'withdraw'),response,True)

@router.get('/students/me/announcements')
def feed(response:Response,limit:int=Query(30,ge=1,le=100),offset:int=Query(0,ge=0),course_id:Optional[str]=Query(None,max_length=255),important:bool=False,search:Optional[str]=Query(None,max_length=200),saved:bool=False,unread:bool=False,user=Depends(get_current_user)):
    return run(user,'student',lambda c,p:{'posts':extras.feed(c,p,limit,offset,course_id,important,search,saved,unread)},response)

@router.get('/students/me/announcements/{post_id}')
def student_detail(post_id:int,response:Response,user=Depends(get_current_user)):
    return run(user,'student',lambda c,p:extras.enrich(c,p,[s.student_post(c,p,post_id)])[0],response)
