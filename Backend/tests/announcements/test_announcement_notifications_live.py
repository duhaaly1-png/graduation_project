"""Live A5 PostgreSQL checks; all fixture changes roll back, including on failure."""
from sqlalchemy import text
from fastapi import HTTPException
from unittest.mock import patch
from announcements import service as s, notification_bridge as b
from notifications import student_notifications as n


def run_checks(c):
    passed=0
    def check(label,ok):
        nonlocal passed
        if not ok: raise AssertionError(label)
        passed+=1; print('PASS |',label,flush=True)
    def deny(label,fn,*args):
        try: fn(*args)
        except HTTPException as exc: check(label,exc.status_code==404)
        else: raise AssertionError(label)
    def actual(pid):
        return s.rows(c,'''SELECT * FROM public.student_notifications
          WHERE source_type='instructor' AND source_key=:key ORDER BY student_id''',key=b.source_key(pid))
    uid,iid=s.authorize(c,{'sub':'INS0001','role':'instructor'},'instructor')
    sid=s.authorize(c,{'sub':'FCDS20260001','role':'student'},'student')
    target=next((r for r in s.assignments(c,iid) if r['course_id']=='00110N'),None)
    check('Established instructor course available',target is not None)
    cid,tid=target['course_id'],target['timetable_id']
    eligible=set(s.enrollment_candidates(c,cid,tid))
    check('Demo student and multiple course recipients',sid in eligible and len(eligible)>1)
    outside=next((r['student_id'] for r in s.rows(c,'SELECT student_id FROM public.students ORDER BY student_id') if r['student_id'] not in eligible),None)
    check('Non-enrolled student available',outside is not None)
    base=n.notification_counts(c,sid); outside_base=n.notification_counts(c,outside)
    data=dict(course_id=cid,timetable_id=tid,title='Temporary A5 test',content='Rollback-only project test.',is_important=True,is_pinned=False,notify_students=True)
    pid=s.create_post(c,uid,iid,data)['post_id']
    check('Draft creates no notifications',not actual(pid))
    try: b.publish(c,'not-the-author',iid,pid)
    except HTTPException as exc: check('Unauthorized publication rejected without alerts',exc.status_code==404 and not actual(pid))
    else: raise AssertionError('Unauthorized publication succeeded')
    result=b.publish(c,uid,iid,pid); alerts=actual(pid)
    check('Publication succeeds',result['status']=='published')
    check('All course recipients exactly once',len(alerts)==len(eligible) and {r['student_id'] for r in alerts}==eligible)
    check('No outside notification',outside not in {r['student_id'] for r in alerts} and n.notification_counts(c,outside)==outside_base)
    check('Course category and high priority',all(r['category']=='course' and r['priority']=='high' and r['action_target']=='announcements' for r in alerts))
    expected=b.candidate(result)
    check('Correct English and Arabic messages',all(all(r[k]==expected[k] for k in ('title_en','title_ar','message_en','message_ar')) for r in alerts))
    check('Unread counter increments once',n.notification_counts(c,sid)['unread_count']==base['unread_count']+1)
    b.publish(c,uid,iid,pid)
    check('Repeated publication does not duplicate',len(actual(pid))==len(eligible))
    check('Existing persistence unique key prevents duplicate',n.persist_notifications(c,sid,[expected])==0)
    item=next(r for r in alerts if r['student_id']==sid)
    nid=item['notification_id']
    listing=n.list_notifications(c,sid,category='course',limit=100)
    check('Notification list includes exact post ID',any(r['notification_id']==nid and r.get('action_post_id')==pid and 'source_key' not in r for r in listing['notifications']))
    check('Post opens using A4.1 security',s.student_post(c,sid,pid)['post_id']==pid)
    deny('Non-enrolled cannot open post',s.student_post,c,outside,pid)
    check('Non-owner cannot mark notification read',n.mark_read(c,outside,nid) is None)
    check('Read updates counter',n.mark_read(c,sid,nid)['is_read'] and n.notification_counts(c,sid)['unread_count']==base['unread_count'])
    check('Read timestamp preserved',n.mark_read(c,sid,nid)['read_at']==n.mark_read(c,sid,nid)['read_at'])
    # Demonstrate cross-section recipients through actual timetable data, not synthetic IDs.
    regs=s.rows(c,'''SELECT DISTINCT r.student_id, scope.section_id FROM ('''+s.SECTION_SCOPE+''') scope
       JOIN smart_timetable.course_registrations r ON r.section_id=scope.section_id
       WHERE scope.course_id=:cid AND scope.timetable_id=:tid AND r.status='Registered' ''',cid=cid,tid=tid)
    original={r['section_id'] for r in regs if r['student_id']==sid}
    other=next((r['student_id'] for r in regs if r['student_id'] in eligible and r['student_id']!=sid and r['section_id'] not in original),None)
    check('Another section receives same announcement',other is not None and any(r['student_id']==other for r in alerts) and s.student_post(c,other,pid)['post_id']==pid)
    s.transition(c,uid,iid,pid,'withdraw')
    check('Withdrawal hides alert from notification counts',n.notification_counts(c,sid)==base)
    check('Withdrawal retains notification history in database',len(actual(pid))==len(eligible))
    deny('Withdrawal prevents notification navigation',s.student_post,c,sid,pid)
    silent=s.create_post(c,uid,iid,dict(data,notify_students=False))['post_id']
    b.publish(c,uid,iid,silent)
    check('Opt-out publishes without notifications',not actual(silent) and s.student_post(c,sid,silent)['post_id']==silent)
    failed=s.create_post(c,uid,iid,data)['post_id']
    original_persist=n.persist_notifications; calls=0
    def fail_after_one(conn,student,candidates):
        nonlocal calls
        calls+=1
        if calls==2: raise RuntimeError('Intentional test failure')
        return original_persist(conn,student,candidates)
    try:
        with c.begin_nested():
            with patch.object(n,'persist_notifications',side_effect=fail_after_one):
                b.publish(c,uid,iid,failed)
    except RuntimeError as exc:
        if str(exc)!='Intentional test failure': raise
    else: raise AssertionError('Expected injected failure')
    check('Failed delivery rolls back publication and inserted alerts',calls==2 and not actual(failed) and s.owner_post(c,uid,failed)['status']=='draft')
    print('Actual eligible course students:',len(eligible))
    print(f'=== FINAL TEST SUMMARY ===\nPassed: {passed}\nFailed: 0\nTotal: {passed}\nSUCCESS | A5 database checks passed')


def main():
    from database import engine
    with engine.connect() as c:
        tx=c.begin()
        try:
            c.execute(text('SET TRANSACTION ISOLATION LEVEL SERIALIZABLE'))
            run_checks(c)
        finally:
            tx.rollback(); print('ROLLBACK | No test records committed; identity sequences may advance')

if __name__=='__main__': main()
