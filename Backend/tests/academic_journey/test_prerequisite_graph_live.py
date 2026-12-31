"""Run against the local UniMate DB; no writes or API calls."""
import json
from academic_journey.prerequisite_graph import PrerequisiteGraph
from database import engine
from sqlalchemy import text

EXPECTED = {
    'Cyber Security Program': (55, 60, {}),
    'Data Science & Artificial Intelligence': (64, 67, {'01413N':['01402N'], '01409N':['01303N']}),
    'Intelligent Systems': (55, 51, {}),
}


def main():
    passed = failed = 0
    def check(label, ok):
        nonlocal passed, failed
        passed += bool(ok)
        failed += not bool(ok)
        print(('PASS' if ok else 'FAIL') + ' | ' + label)
    with engine.connect() as conn:
        with conn.begin():
            conn.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
            programs = conn.execute(text('SELECT DISTINCT program_name FROM public.anu_program_courses ORDER BY program_name')).scalars().all()
            check('Expected programs present', set(programs) == set(EXPECTED))
            for name in programs:
                print('\n=== ' + name + ' ===')
                try:
                    graph = PrerequisiteGraph.load(conn.connection, name)
                    a = graph.audit()
                except (ValueError, LookupError) as exc:
                    check('Curriculum parsed: ' + str(exc), False)
                    continue
                if name not in EXPECTED:
                    check('Program baseline available', False)
                    continue
                count, edges, external = EXPECTED[name]
                check('Course count matches audit', a['course_count'] == count)
                check('Core count and credits match audit', a['core_count'] == 37 and float(a['core_credits']) == 109)
                check('Prerequisite edge count matches audit', a['edge_count'] == edges)
                check('External dependencies match audit', a['external_dependencies'] == external)
                check('No prerequisite cycles', not a['cycle_groups'])
                order = {k:i for i,k in enumerate(a['topological_order'])}
                check('Every internal prerequisite precedes its course', len(order) == count and all(order[p] < order[k] for k,c in graph.courses.items() for p in c.prerequisites if p in graph.courses))
                eligible = graph.eligibility()['eligible']
                check('No unsatisfied prerequisites in initial eligible set', set(eligible) == {k for k,c in graph.courses.items() if not c.prerequisites})
                print(json.dumps({k:v for k,v in a.items() if k not in ('topological_order','bottlenecks')}, indent=2))
                print('Top 5 bottlenecks:', json.dumps(a['bottlenecks'][:5], indent=2))
                print('Initially eligible without assumed completions:', ', '.join(eligible))
    print(f'\n=== FINAL TEST SUMMARY ===\nPassed: {passed}\nFailed: {failed}\nTotal: {passed+failed}')
    if failed:
        raise SystemExit(1)
    print('SUCCESS | Live prerequisite graph verified')

if __name__ == '__main__':
    main()
