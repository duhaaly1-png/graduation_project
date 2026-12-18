"""Read-only check of the refined planner for the two project accounts."""
from sqlalchemy import text
from database import engine
from academic_journey.refinement import RefinedStudentJourney


def main():
    passed=failed=0
    def check(label,condition):
        nonlocal passed,failed
        passed+=bool(condition); failed+=not bool(condition)
        print(('PASS' if condition else 'FAIL')+' | '+label)
    for sid,extended,expected_cap in [('FCDS20260001',False,18),('2305002',False,18),('2305002',True,21)]:
        print(f'\n=== {sid} | extended requested: {extended} ===')
        with engine.connect() as conn:
            with conn.begin():
                conn.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
                p=RefinedStudentJourney().plan(conn.connection,sid,assume_recorded_passes=True,request_extended=extended)
        s=p.get('sequencing',{});a=p.get('audit') or {};before=s.get('before',{});after=s.get('after',{})
        check('Valid student-specific plan',p.get('status') in ('optimal','feasible') and a.get('valid') is True and p.get('student_context',{}).get('student',{}).get('student_id')==sid)
        check('GPA policy enforced',p.get('workload',{}).get('planning_credit_limit')==expected_cap and all(t['credit_hours']<=expected_cap for t in p.get('semesters',[])))
        check('Selected courses preserved',s.get('selected_courses_preserved') is True)
        check('Semester count preserved',s.get('semester_count_preserved') is True)
        check('Priority score not worsened',bool(before and after) and after['priority_timing_score']<=before['priority_timing_score'])
        check('Credit spread not worsened',bool(before and after) and after['load_spread_units']<=before['load_spread_units'])
        check('Planning only',p.get('planning_only') is True and p.get('registration_authorized') is False and p.get('graduation_certified') is False)
        print('Refinement:',s.get('status'),'| Solver:',s.get('solver_status'))
        print('Before:',before,'\nAfter:',after)
        for t in p.get('semesters',[]): print('Semester',t['semester_index'],'|',t['credit_hours'],'CH |',', '.join(r['course_code'] for r in t['courses']))
    print(f'\n=== FINAL TEST SUMMARY ===\nPassed: {passed}\nFailed: {failed}\nTotal: {passed+failed}')
    if failed: raise SystemExit(1)
    print('SUCCESS | Academic sequencing verified')

if __name__=='__main__': main()
