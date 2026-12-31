import unittest
import importlib.util
from copy import deepcopy
from academic_journey.prerequisite_graph import PrerequisiteGraph
from academic_journey.refinement import priority_weights, sequencing_metrics, audit_refinement, refine_plan
from academic_journey.optimizer import validate_plan

HAS_SOLVER = importlib.util.find_spec('ortools') is not None

def row(k,p='None',ch=3,required=True):
    return dict(course_code=k,course_title=k,credit_hours=ch,is_required=required,prerequisites=p)

def graph():
    return PrerequisiteGraph([row('A'),row('B','A'),row('C','A'),row('D'),row('E'),row('F'),row('G',required=False),row('H',required=False)])

def make_plan(g, terms, cap=12, target=0, done=()):
    return dict(status='optimal',optimal=True,workload={'planning_credit_limit':cap},
        assumed_completed_courses=list(done),elective_target_credits=target,
        semesters=[{'semester_index':i,'courses':[{'course_code':k,'course_title':g.courses[k].title} for k in term]} for i,term in enumerate(terms,1)],
        audit=validate_plan(g,done,target,cap,terms),planning_only=True,registration_authorized=False,graduation_certified=False)

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.g=graph(); self.baseline=[['D','E'],['A','F'],['B','C']]; self.better=[['A','D'],['B','E'],['C','F']]
    def audit(self,b,p): return audit_refinement(self.g,[],0,12,b,p)
    def test_weights(self): self.assertEqual(priority_weights(self.g,[],['A','B','G']),{'A':3,'B':1,'G':0})
    def test_completed_descendants_excluded(self): self.assertEqual(priority_weights(self.g,['B'],['A'])['A'],2)
    def test_earlier_bottleneck(self):
        _,b,a=self.audit(self.baseline,self.better); self.assertLess(a['priority_timing_score'],b['priority_timing_score'])
    def test_reverse_regression(self):
        with self.assertRaises(ValueError): self.audit(self.better,self.baseline)
    def test_same_term_prereq(self):
        with self.assertRaises(ValueError): self.audit(self.baseline,[['A','B'],['D','E'],['C','F']])
    def test_course_set(self):
        with self.assertRaises(ValueError): self.audit(self.baseline,[['A','D','G'],['B','E'],['C','F']])
    def test_term_count(self):
        with self.assertRaises(ValueError): self.audit(self.baseline,[['A','D','E'],['B','C','F']])
    def test_balance_regression(self):
        with self.assertRaises(ValueError): self.audit(self.baseline,[['A','D','E','F'],['B'],['C']])
    def test_metrics_units(self): self.assertEqual(sequencing_metrics(self.g,[],[['A'],['D','E']])['load_spread_units'],300)
    def test_no_plan(self): self.assertEqual(refine_plan(self.g,{'status':'gpa_unavailable'})['sequencing']['status'],'not_applicable')
    def test_empty(self):
        p=make_plan(self.g,[],done=['A','B','C','D','E','F']); r=refine_plan(self.g,p)
        self.assertEqual(r['sequencing']['status'],'baseline_retained');self.assertEqual(r['audit']['semester_count'],0)
    def test_one_term_immutable(self):
        p=make_plan(self.g,[['B','C','D','E']],done=['A','F']); copy=deepcopy(p); r=refine_plan(self.g,p)
        self.assertEqual(p,copy);self.assertTrue(r['audit']['valid']);self.assertFalse(r['registration_authorized'])
    def test_invalid_timeout(self):
        with self.assertRaises(ValueError): refine_plan(self.g,{'status':'unknown'},time_limit=float('nan'))

@unittest.skipUnless(HAS_SOLVER,'OR-Tools unavailable')
class SolverTests(unittest.TestCase):
    def test_bottleneck_improvement(self):
        g=graph();p=make_plan(g,[['D','E'],['A','F'],['B','C']]);r=refine_plan(g,p)
        self.assertEqual(r['sequencing']['status'],'improved'); self.assertEqual(r['audit'],p['audit'])
    def test_balance_improvement(self):
        g=PrerequisiteGraph([row(k,required=False) for k in 'ABCDEF']);p=make_plan(g,[list('ABCD'),list('EF')],target=18)
        r=refine_plan(g,p);self.assertEqual(r['sequencing']['after']['load_spread_units'],0)
    def test_completed_prerequisite(self):
        g=graph();p=make_plan(g,[['B','D'],['C','E','F']],done=['A']);r=refine_plan(g,p)
        self.assertTrue(r['audit']['valid']);self.assertNotIn('A',[x['course_code'] for t in r['semesters'] for x in t['courses']])
    def test_unchanged_optimal(self):
        g=PrerequisiteGraph([row('A'),row('B','A')]);p=make_plan(g,[['A'],['B']]);r=refine_plan(g,p)
        self.assertEqual(r['sequencing']['status'],'baseline_retained')

if __name__=='__main__': unittest.main()
