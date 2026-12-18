import importlib.util
import unittest
from decimal import Decimal
from academic_journey.prerequisite_graph import PrerequisiteGraph
from academic_journey.workload import WorkloadPolicy
from academic_journey.optimizer import optimize_journey, validate_plan, units

HAS_SOLVER = importlib.util.find_spec('ortools') is not None
POLICY = WorkloadPolicy(Decimal('2'), Decimal('3.333'), 12, 18, 21, 'Test policy')

def row(k, prereq='None', required=True, credits=3):
    return dict(course_code=k, course_title=k, credit_hours=credits, is_required=required, prerequisites=prereq)

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.graph = PrerequisiteGraph([row('A'),row('B','A'),row('C','B',False),row('D','Z',False)])
    def test_valid(self):
        self.assertEqual(validate_plan(self.graph, [], 3, 12, [['A'],['B'],['C']])['planned_credits'],9)
    def test_same_semester(self):
        with self.assertRaises(ValueError): validate_plan(self.graph, [], 0, 12,[['A','B']])
    def test_external(self):
        with self.assertRaises(ValueError): validate_plan(self.graph, [], 3, 12,[['A'],['B','D']])
    def test_duplicate(self):
        with self.assertRaises(ValueError): validate_plan(self.graph, [], 0, 12,[['A'],['B','A']])
    def test_credit_overload(self):
        with self.assertRaises(ValueError): validate_plan(self.graph, ['A'], 3, 3,[['B','D']])
    def test_missing_required(self):
        with self.assertRaises(ValueError): validate_plan(self.graph, [], 0, 12,[['A']])
    def test_missing_elective(self):
        with self.assertRaises(ValueError): validate_plan(self.graph, [], 3, 12,[['A'],['B']])
    def test_completed(self):
        self.assertTrue(validate_plan(self.graph,['A','Z'],3,12,[['B','D']])['valid'])
    def test_unavailable_gpa(self):
        self.assertEqual(optimize_journey(self.graph,POLICY,None,elective_target=3)['status'],'gpa_unavailable')
    def test_blocked_core(self):
        g=PrerequisiteGraph([row('A','Z')])
        self.assertEqual(optimize_journey(g,POLICY,2,elective_target=0)['status'],'infeasible')
    def test_blocked_elective_target(self):
        self.assertEqual(optimize_journey(self.graph,POLICY,2,elective_target=6)['status'],'infeasible')
    def test_cycle(self):
        g=PrerequisiteGraph([row('A','B'),row('B','A')])
        with self.assertRaises(ValueError): optimize_journey(g,POLICY,2,elective_target=0)
    def test_finished(self):
        self.assertEqual(optimize_journey(self.graph,POLICY,2,elective_target=3,completed=['A','B','C'])['audit']['semester_count'],0)
    def test_exact_credits(self):
        self.assertEqual(units('2.25'),225)
        with self.assertRaises(ValueError): units('2.001')

@unittest.skipUnless(HAS_SOLVER, 'OR-Tools unavailable')
class SolverTests(unittest.TestCase):
    def test_chain(self):
        g=PrerequisiteGraph([row('A'),row('B','A'),row('C','B')])
        p=optimize_journey(g,POLICY,2,elective_target=0,max_semesters=4)
        self.assertEqual(p['status'],'optimal'); self.assertEqual(p['audit']['semester_count'],3)
    def test_load_limits(self):
        g=PrerequisiteGraph([row('C'+str(i)) for i in range(7)])
        for gpa,ext,expected in [('1.9',True,2),('2',False,2),('3.333',True,2),('3.334',True,1)]:
            with self.subTest(gpa=gpa,ext=ext):
                p=optimize_journey(g,POLICY,gpa,elective_target=0,request_extended=ext,max_semesters=3)
                self.assertEqual(p['status'],'optimal'); self.assertEqual(p['audit']['semester_count'],expected)
    def test_elective_selection(self):
        g=PrerequisiteGraph([row('A'),row('B','Z',False),row('C','A',False),row('D','None',False,2)])
        p=optimize_journey(g,POLICY,2,elective_target=2,max_semesters=3)
        self.assertEqual(p['audit']['planned_elective_credits'],2)
        self.assertEqual(p['audit']['semester_count'],1)
    def test_elective_prerequisite(self):
        g=PrerequisiteGraph([row('A','B'),row('B','None',False)])
        p=optimize_journey(g,POLICY,2,elective_target=0,max_semesters=3)
        self.assertEqual(p['audit']['semester_count'],2)
    def test_completed_electives_count(self):
        g=PrerequisiteGraph([row('A'),row('B','None',False),row('C','None',False)])
        p=optimize_journey(g,POLICY,2,elective_target=3,completed=['B'],max_semesters=3)
        self.assertEqual(p['audit']['planned_elective_credits'],0)
    def test_short_horizon(self):
        g=PrerequisiteGraph([row('A'),row('B','A')])
        self.assertEqual(optimize_journey(g,POLICY,2,elective_target=0,max_semesters=1)['status'],'infeasible')

if __name__ == '__main__': unittest.main()
