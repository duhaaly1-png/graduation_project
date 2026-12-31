"""Explicit rollback-only test with the authorized project demo accounts."""
from database import engine
from announcements import service as s
from fastapi import HTTPException
from sqlalchemy import text

passed=0
def check(label, condition):
    global passed
    if not condition: raise AssertionError(label)
    passed+=1
    print('PASS |',label)
def denied(label, status, fn, *args):
    try: fn(*args)
    except HTTPException as exc: check(label,exc.status_code==status)
    else: raise AssertionError(label)

def main():
    with engine.connect() as c:
        tx=c.begin()
        try:
            c.execute(text('SET TRANSACTION ISOLATION LEVEL SERIALIZABLE'))
            uid,iid=s.authorize(c,{'sub':'INS0001','role':'instructor'},'instructor')
            sid=s.authorize(c,{'sub':'FCDS20260001','role':'student'},'student')
            check('Demo mapping verified',iid=='INST-PROF-026')
            choices=s.assignments(c,iid)
            target=next((r for r in choices if r['course_id']=='00110N' and r['section_id']=='SEC-00110N-SHARED-G1A'),None)
            check('Published assigned test section available',target is not None)
            data=dict(timetable_id=target['timetable_id'],course_id=target['course_id'],section_ids=[target['section_id']],title='Temporary A3 verification',content='Rollback-only project test.',is_pinned=False,is_important=False,notify_students=False)
            denied('Reject unauthorized audience',403,s.create_post,c,uid,iid,dict(data,section_ids=['INVALID-TEST-SECTION']))
            draft=s.create_post(c,uid,iid,data); pid=draft['post_id']
            check('Draft created',draft['status']=='draft')
            denied('Draft hidden from registered student',404,s.student_post,c,sid,pid)
            denied('Other author cannot edit',404,s.edit_post,c,'non-owner',iid,pid,{'title':'no'})
            published=s.transition(c,uid,iid,pid,'publish')
            check('Post published',published['status']=='published' and published['published_at'] is not None)
            check('Registered student sees post',s.student_post(c,sid,pid)['post_id']==pid)
            check('Post appears in feed',any(r['post_id']==pid for r in s.student_feed(c,sid,100,0,search=data['title'])))
            # Choose an actual student outside the audience; no token or account is created.
            eligible=set(s.enrollment_candidates(c,target['course_id'],target['timetable_id']))
            outside=next((r['student_id'] for r in s.rows(c,'SELECT student_id FROM public.students ORDER BY student_id')
                          if r['student_id'] not in eligible),None)
            check('Non-recipient exists',outside is not None)
            denied('Non-recipient cannot see post',404,s.student_post,c,outside,pid)
            edited=s.edit_post(c,uid,iid,pid,{'title':'Temporary edited verification','is_pinned':True})
            check('Author edit persisted',edited['is_pinned'] and edited['title']=='Temporary edited verification')
            check('Publish is idempotent',s.transition(c,uid,iid,pid,'publish')['published_at']==published['published_at'])
            check('Withdraw succeeds',s.transition(c,uid,iid,pid,'withdraw')['status']=='withdrawn')
            denied('Withdrawn post hidden',404,s.student_post,c,sid,pid)
            denied('Withdrawn post cannot republish',409,s.transition,c,uid,iid,pid,'publish')
        finally:
            tx.rollback()
            print('ROLLBACK | No test posts committed (identity sequence may advance)')
    print(f'=== FINAL TEST SUMMARY ===\nPassed: {passed}\nFailed: 0\nTotal: {passed}\nSUCCESS | A3 database checks passed')

if __name__=='__main__': main()
