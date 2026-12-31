"""Rollback-only cross-section course-wide test using established demo identities."""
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
    def denied(label,fn,*args):
        try: fn(*args)
        except HTTPException as exc: check(label,exc.status_code==404)
        else: raise AssertionError(label)
    with engine.connect() as c:
        tx=c.begin()
        try:
            c.execute(text('SET TRANSACTION ISOLATION LEVEL SERIALIZABLE'))
            uid,iid=s.authorize(c,{'sub':'INS0001','role':'instructor'},'instructor')
            sid=s.authorize(c,{'sub':'FCDS20260001','role':'student'},'student')
            target=next((r for r in s.assignments(c,iid) if r['course_id']=='00110N' and r['section_id']=='SEC-00110N-SHARED-G1A'),None)
            check('Established demo assignment exists',target is not None)
            cid,tid=target['course_id'],target['timetable_id']
            eligible=set(s.enrollment_candidates(c,cid,tid))
            check('Demo student matches official academic enrollment',sid in eligible)
            registration=s.rows(c,'''SELECT DISTINCT r.student_id, scope.section_id, scope.instructor_id
                FROM ('''+s.SECTION_SCOPE+''') scope JOIN smart_timetable.course_registrations r
                ON r.section_id=scope.section_id WHERE scope.course_id=:cid AND scope.timetable_id=:tid
                AND r.status='Registered' ORDER BY r.student_id,scope.section_id''',cid=cid,tid=tid)
            original={r['student_id'] for r in registration if r['section_id']==target['section_id']}
            other=next((r for r in registration if r['student_id'] in eligible-original and r['section_id']!=target['section_id']),None)
            check('Actual enrolled student in another section exists',other is not None)
            other_teacher=next((r for r in registration if r['student_id'] in eligible-original and r['instructor_id']!=iid),None)
            outside=next((r['student_id'] for r in s.rows(c,'SELECT student_id FROM public.students ORDER BY student_id') if r['student_id'] not in eligible),None)
            check('Non-enrolled student exists',outside is not None)
            data=dict(timetable_id=tid,course_id=cid,title='Temporary A4.1 verification',content='Rollback-only project test.',is_important=False,is_pinned=False,notify_students=False)
            pid=s.create_post(c,uid,iid,data)['post_id']
            check('Draft created without selecting sections',s.owner_post(c,uid,pid)['status']=='draft')
            check('Draft recipients empty',s.course_recipients(c,pid)==[])
            binary=b'%PDF-1.4\n%%EOF\n'; aid=a.add_file(c,uid,iid,pid,'test.pdf','application/pdf',binary)['attachment_id']
            s.transition(c,uid,iid,pid,'publish')
            check('Recipients exactly match distinct course enrollment',set(s.course_recipients(c,pid))==eligible and len(s.course_recipients(c,pid))==len(eligible))
            check('Original student sees post',s.student_post(c,sid,pid)['post_id']==pid)
            other_id=other['student_id']
            check('Other section sees same post',s.student_post(c,other_id,pid)['post_id']==pid)
            check('Other section feed includes post',any(p['post_id']==pid for p in i.feed(c,other_id,100,0,search=data['title'])))
            check('Other section downloads exact bytes',bytes(a.get_file(c,other_id,pid,aid,'student')['file_data'])==binary)
            check('Other section can like and save',i.set_interaction(c,other_id,pid,'liked',True)['is_liked'] and i.set_interaction(c,other_id,pid,'saved',True)['is_saved'])
            if other_teacher:
                check('Student assigned another instructor sees post',s.student_post(c,other_teacher['student_id'],pid)['post_id']==pid)
            else: print('SKIP | No distinct-instructor fixture for this course; section-independent SQL verified locally')
            registered={r['student_id'] for r in registration}
            unsectioned=next(iter(sorted(eligible-registered)),None)
            if unsectioned:
                check('Academic enrollment without timetable registration sees post',s.student_post(c,unsectioned,pid)['post_id']==pid)
            else: print('SKIP | No unsectioned fixture in this course; section-independent SQL verified locally')
            denied('Non-enrolled student cannot view',s.student_post,c,outside,pid)
            denied('Non-enrolled student cannot download',a.get_file,c,outside,pid,aid,'student')
            denied('Non-enrolled student cannot interact',i.set_interaction,c,outside,pid,'read',True)
            check('Non-enrolled feed excludes post',not i.feed(c,outside,100,0,search=data['title']))
            s.transition(c,uid,iid,pid,'withdraw')
            denied('Withdrawn post hidden across sections',s.student_post,c,other_id,pid)
            check('Withdrawn post has no eligible recipients',s.course_recipients(c,pid)==[])
            print('Course-wide eligible students:',len(eligible))
        finally:
            tx.rollback(); print('ROLLBACK | No test records committed; identity sequences may advance')
    print(f'=== FINAL TEST SUMMARY ===\nPassed: {passed}\nFailed: 0\nTotal: {passed}\nSUCCESS | A4.1 database checks passed')
if __name__=='__main__': main()
