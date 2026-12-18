"""Read-only integration checks for two previously verified project accounts."""
from sqlalchemy import text
from database import engine
from academic_journey.student import StudentJourney


def main():
    passed=failed=0
    def check(label,ok):
        nonlocal passed,failed
        passed+=bool(ok); failed+=not bool(ok)
        print(('PASS' if ok else 'FAIL')+' | '+label)
    for sid in ['FCDS20260001','2305002']:
        print('\n=== '+sid+' ===')
        for assumed in [False,True]:
            with engine.connect() as conn:
                with conn.begin():
                    conn.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
                    p=StudentJourney().plan(conn.connection,sid,assume_recorded_passes=assumed)
            print('Scenario:',assumed,'| Status:',p['status'])
            c=p.get('student_context',{})
            check('Correct student',c.get('student',{}).get('student_id')==sid)
            check('Validated plan',p.get('status') in ('optimal','feasible') and bool(p.get('audit',{}).get('valid')) if p.get('audit') else False)
            check('Official completions not invented',c.get('confirmed_completed_courses')==[] and c.get('official_cumulative_gpa') is None)
            check('Explicit completion assumption',p.get('assumed_completed_courses')==(c.get('provisional_pass_candidates') if assumed else []))
            check('Expected provisional credit limit',p.get('workload',{}).get('planning_credit_limit')==18)
            check('No assumed course repeated',not set(p.get('assumed_completed_courses',[])) & {r['course_code'] for t in p.get('semesters',[]) for r in t['courses']})
            check('Planning only',p.get('planning_only') is True and p.get('registration_authorized') is False and p.get('graduation_certified') is False)
            print('GPA:',c.get('estimated_gpa_unrounded'),'| candidates:',c.get('provisional_pass_candidates'))
            print('Missing prerequisite evidence:',c.get('candidate_missing_prerequisite_evidence'))
            print('Assumed credits:',p.get('assumed_core_credits'),p.get('assumed_elective_credits'),'| Audit:',p.get('audit'))
    print(f'\n=== FINAL TEST SUMMARY ===\nPassed: {passed}\nFailed: {failed}\nTotal: {passed+failed}')
    if failed: raise SystemExit(1)
    print('SUCCESS | Student-specific planning verified')

if __name__=='__main__': main()
