"""Read-only full-curriculum hypothetical planning; not student eligibility."""
from database import engine
from sqlalchemy import text
from academic_journey.workload import WorkloadPolicy
from academic_journey.prerequisite_graph import PrerequisiteGraph
from academic_journey.optimizer import optimize_journey, validate_plan


def main():
    with engine.connect() as conn:
        with conn.begin():
            conn.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
            policy=WorkloadPolicy.load(conn.connection)
            names=conn.execute(text('SELECT DISTINCT program_name FROM public.anu_program_courses ORDER BY program_name')).scalars().all()
            graphs=[(name,PrerequisiteGraph.load(conn.connection,name)) for name in names]
    if not graphs:
        raise RuntimeError('No curricula available')
    passed=failed=0
    def check(label, ok):
        nonlocal passed, failed
        passed+=bool(ok); failed+=not bool(ok)
        print(('PASS' if ok else 'FAIL')+' | '+label)
    for name,graph in graphs:
        print('\n=== '+name+' ===')
        for gpa,extended in [('1.9',False),('2.79',False),('3.5',True)]:
            print(f'\nHypothetical GPA: {gpa}, extended requested: {extended}')
            p=optimize_journey(graph,policy,gpa,elective_target=30,request_extended=extended,max_semesters=20,time_limit=20)
            cap=p['workload']['planning_credit_limit']
            print('Status:',p['status'],'| cap:',cap,'| blocked:',p.get('blocked_courses'))
            check('Feasible validated plan found',p['status'] in ('optimal','feasible'))
            if not p['audit']:
                print('No plan returned; investigate status and time limit.')
                continue
            terms=[[c['course_code'] for c in term['courses']] for term in p['semesters']]
            a=validate_plan(graph,[],30,cap,terms)
            check('Independent constraint audit',a['valid'])
            check('All required credits covered',a['planned_core_credits']==float(sum(c.credits for c in graph.courses.values() if c.required)))
            check('Elective target met',a['planned_elective_credits']>=30)
            check('No registration or graduation authorization',not p['registration_authorized'] and not p['graduation_certified'])
            for t in p['semesters']:
                print(f"Semester {t['semester_index']:2} | {t['credit_hours']:5.2f} CH | "+', '.join(c['course_code'] for c in t['courses']))
            print('Total:',a,'| Proven optimal:',p['optimal'])
    print(f'\n=== FINAL TEST SUMMARY ===\nPassed: {passed}\nFailed: {failed}\nTotal: {passed+failed}')
    if failed: raise SystemExit(1)
    print('SUCCESS | All curriculum planning checks passed')

if __name__=='__main__': main()
