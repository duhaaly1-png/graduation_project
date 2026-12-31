"""A4 router. Uses the same A3 transaction/auth wrapper."""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import StrictBool, constr
from auth import get_current_user
from .routes import run, StrictModel
from . import interactions as i, attachments as a

router=APIRouter(tags=['Announcements'])
class Interaction(StrictModel):
    enabled: StrictBool
class Link(StrictModel):
    file_name: constr(min_length=1,max_length=255)
    url: constr(min_length=1,max_length=2048)

@router.patch('/students/me/announcements/{post_id}/interactions/{kind}')
def interact(post_id:int,kind:Literal['liked','saved','read'],body:Interaction,response:Response,user=Depends(get_current_user)):
    return run(user,'student',lambda c,p:i.set_interaction(c,p,post_id,kind,body.enabled),response,True)

@router.get('/instructors/me/announcements/{post_id}/statistics')
def stats(post_id:int,response:Response,user=Depends(get_current_user)):
    return run(user,'instructor',lambda c,p:i.statistics(c,p[0],post_id),response)

@router.post('/instructors/me/announcements/{post_id}/attachments/file',status_code=201)
async def upload(post_id:int,request:Request,response:Response,file_name:str=Query(...,min_length=1,max_length=255),user=Depends(get_current_user)):
    # Authenticate and authorize before buffering bytes; recheck in write transaction.
    await run_in_threadpool(run,user,'instructor',lambda c,p:a.editable(c,*p,post_id),response,True)
    mime=request.headers.get('content-type','').split(';',1)[0].strip().lower()
    if mime not in a.TYPES: raise HTTPException(415,'Only PNG, JPEG and PDF are supported')
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>a.MAX_BYTES: raise HTTPException(413,'File exceeds 10 MB')
        data.extend(chunk)
    return await run_in_threadpool(run,user,'instructor',lambda c,p:a.add_file(c,*p,post_id,file_name,mime,bytes(data)),response,True)

@router.post('/instructors/me/announcements/{post_id}/attachments/link',status_code=201)
def link(post_id:int,body:Link,response:Response,user=Depends(get_current_user)):
    return run(user,'instructor',lambda c,p:a.add_link(c,*p,post_id,body.file_name,body.url),response,True)

@router.delete('/instructors/me/announcements/{post_id}/attachments/{attachment_id}')
def remove(post_id:int,attachment_id:int,response:Response,user=Depends(get_current_user)):
    return run(user,'instructor',lambda c,p:a.remove(c,*p,post_id,attachment_id),response,True)

@router.get('/instructors/me/announcements/{post_id}/attachments')
def instructor_list(post_id:int,response:Response,user=Depends(get_current_user)):
    return run(user,'instructor',lambda c,p:{'attachments':a.list_attachments(c,p[0],post_id,'instructor')},response)

@router.get('/students/me/announcements/{post_id}/attachments')
def student_list(post_id:int,response:Response,user=Depends(get_current_user)):
    return run(user,'student',lambda c,p:{'attachments':a.list_attachments(c,p,post_id,'student')},response)


def download(user,role,response,post_id,attachment_id):
    f=run(user,role,lambda c,p:a.get_file(c,p[0] if role=='instructor' else p,post_id,attachment_id,role),response)
    return Response(content=bytes(f['file_data']),media_type=f['mime_type'],headers=a.download_headers(f['file_name'],f['mime_type']))

@router.get('/instructors/me/announcements/{post_id}/attachments/{attachment_id}/download')
def instructor_download(post_id:int,attachment_id:int,response:Response,user=Depends(get_current_user)):
    return download(user,'instructor',response,post_id,attachment_id)

@router.get('/students/me/announcements/{post_id}/attachments/{attachment_id}/download')
def student_download(post_id:int,attachment_id:int,response:Response,user=Depends(get_current_user)):
    return download(user,'student',response,post_id,attachment_id)
