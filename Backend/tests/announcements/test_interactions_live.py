"""Rollback-only integration test. Run only with authorized project demo accounts."""
from database import engine
from announcements import service as s, interactions as i, attachments as a
from fastapi import HTTPException
from sqlalchemy import text


def main():
    passed=0
    def check(label,condition):
        nonlocal passed
        if not condition: raise AssertionError(label)
        passed+=1; print('PASS |',label)
    def denied(label,status,fn,*args):
        try: fn(*args)
        except HTTPException as e: check(label,e.status_code==status)
        else: raise AssertionError(label)
    with engine.connect() as c:
        tx=c.begin()
        try:
            c.execute(text('SET TRANSACTION ISOLATION LEVEL SERIALIZABLE'))
            uid,iid=s.authorize(c,{'sub':'INS0001','role':'instructor'},'instructor')
            sid=s.authorize(c,{'sub':'FCDS20260001','role':'student'},'student')
            target=next((r for r in s.assignments(c,iid) if r['section_id']=='SEC-00110N-SHARED-G1A' and r['course_id']=='00110N'),None)
            check('Authorized demo section available',target is not None)
            eligible=set(s.enrollment_candidates(c,target['course_id'],target['timetable_id']))
            outside=next((r['student_id'] for r in s.rows(c,'SELECT student_id FROM public.students ORDER BY student_id')
                          if r['student_id'] not in eligible),None)
            check('Non-recipient exists',outside is not None)
            data=dict(timetable_id=target['timetable_id'],course_id=target['course_id'],section_ids=[target['section_id']],title='Temporary A4 verification',content='Rollback-only project test.',is_pinned=False,is_important=False,notify_students=False)
            pid=s.create_post(c,uid,iid,data)['post_id']
            # Minimal signature fixture: tests byte storage, not rendering or PDF validity.
            binary=b'%PDF-1.4\n%%EOF\n'
            f=a.add_file(c,uid,iid,pid,'test.pdf','application/pdf',binary); aid=f['attachment_id']
            check('File stored with correct byte size',f['size_bytes']==len(binary))
            l=a.add_link(c,uid,iid,pid,'Reference','https://example.org'); check('HTTPS link stored',l['attachment_type']=='link')
            check('Instructor lists two attachments',len(a.list_attachments(c,uid,pid,'instructor'))==2)
            denied('Draft file hidden',404,a.get_file,c,sid,pid,aid,'student')
            denied('Draft interaction rejected',404,i.set_interaction,c,sid,pid,'liked',True)
            s.transition(c,uid,iid,pid,'publish')
            check('Registered student downloads exact bytes',bytes(a.get_file(c,sid,pid,aid,'student')['file_data'])==binary)
            denied('Outside student download rejected',404,a.get_file,c,outside,pid,aid,'student')
            denied('Outside student interaction rejected',404,i.set_interaction,c,outside,pid,'saved',True)
            denied('Cannot edit published attachments',409,a.remove,c,uid,iid,pid,aid)
            liked=i.set_interaction(c,sid,pid,'liked',True); check('Like persisted',liked['is_liked'] and liked['like_count']==1)
            check('Repeated like does not increment count',i.set_interaction(c,sid,pid,'liked',True)['like_count']==1)
            saved=i.set_interaction(c,sid,pid,'saved',True); check('Save preserves like',saved['is_saved'] and saved['is_liked'])
            check('Saved filter returns post',any(p['post_id']==pid for p in i.feed(c,sid,100,0,search=data['title'],saved=True)))
            check('Unread filter returns unread post',any(p['post_id']==pid for p in i.feed(c,sid,100,0,search=data['title'],unread=True)))
            read=i.set_interaction(c,sid,pid,'read',True); check('Read preserves save and like',read['is_read'] and read['is_saved'] and read['is_liked'])
            check('Read filter hides read post',not i.feed(c,sid,100,0,search=data['title'],unread=True))
            st=i.statistics(c,uid,pid); check('Instructor counts reflect interactions',st=={'like_count':1,'save_count':1,'read_count':1})
            unlike=i.set_interaction(c,sid,pid,'liked',False); check('Unlike preserves save and read',not unlike['is_liked'] and unlike['like_count']==0 and unlike['is_saved'] and unlike['is_read'])
            unsave=i.set_interaction(c,sid,pid,'saved',False); check('Unsave preserves read',not unsave['is_saved'] and unsave['is_read'])
            s.transition(c,uid,iid,pid,'withdraw')
            denied('Withdrawn attachment hidden',404,a.get_file,c,sid,pid,aid,'student')
            denied('Withdrawn interactions rejected',404,i.set_interaction,c,sid,pid,'liked',True)
        finally:
            tx.rollback(); print('ROLLBACK | No test records committed; identity sequences may advance')
    print(f'=== FINAL TEST SUMMARY ===\nPassed: {passed}\nFailed: 0\nTotal: {passed}\nSUCCESS | A4 database checks passed')

if __name__=='__main__': main()
