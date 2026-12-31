import unittest
from academic_journey.prerequisite_graph import PrerequisiteGraph, parse_prerequisites


def row(k, p='None', required=True, credits='3'):
    return dict(course_code=k, course_title=k, credit_hours=credits,
                is_required=required, prerequisites=p)


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.g = PrerequisiteGraph([row('A'), row('B','A'), row('C','A'),
                                    row('D','B, C'), row('E','X',False)])

    def test_none(self):
        self.assertEqual(parse_prerequisites(' None '), frozenset())
    def test_and(self):
        self.assertEqual(parse_prerequisites('B, a, B'), {'A','B'})
    def test_missing(self):
        for value in (None, '', ' '):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_prerequisites(value)
    def test_unsupported(self):
        for value in ('A or B', 'A/B', 'A,', 'None,A', 'A;B'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_prerequisites(value)
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            PrerequisiteGraph([row('A'),row('a')])
    def test_invalid_credits(self):
        for value in ('0','-1','NaN','Infinity',None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                PrerequisiteGraph([row('A',credits=value)])
    def test_unknown_requirement(self):
        with self.assertRaises(ValueError):
            PrerequisiteGraph([row('A',required=None)])
    def test_empty(self):
        with self.assertRaises(ValueError):
            PrerequisiteGraph([])
    def test_topological(self):
        order, blocked = self.g.topological_order()
        self.assertFalse(blocked)
        for k,c in self.g.courses.items():
            for p in c.prerequisites & self.g.courses.keys():
                self.assertLess(order.index(p),order.index(k))
    def test_external(self):
        self.assertEqual(self.g.external_dependencies(), {'E':['X']})
    def test_external_not_eligible(self):
        self.assertNotIn('E',self.g.eligibility()['eligible'])
    def test_external_satisfied(self):
        self.assertIn('E',self.g.eligibility(completed=['X'])['eligible'])
    def test_no_completion(self):
        self.assertEqual(self.g.eligibility()['eligible'],['A'])
    def test_enrolled_not_passed(self):
        self.assertEqual(self.g.eligibility(enrolled=['A'])['eligible'],[])
    def test_completed(self):
        self.assertEqual(self.g.eligibility(completed=['A'])['eligible'],['B','C'])
    def test_all_prereqs(self):
        self.assertNotIn('D',self.g.eligibility(completed=['A','B'])['eligible'])
        self.assertIn('D',self.g.eligibility(completed=['A','B','C'])['eligible'])
    def test_descendants(self):
        self.assertEqual(self.g.descendants('A'),['B','C','D'])
    def test_depth(self):
        self.assertEqual(self.g.chain_depths()['D'],3)
    def test_cycle(self):
        g = PrerequisiteGraph([row('A','B'),row('B','A'),row('C','B'),row('D')])
        self.assertEqual(g.cycle_groups(),[['A','B']])
        self.assertEqual(g.topological_order(),(['D'],['A','B','C']))
        with self.assertRaises(ValueError):
            g.chain_depths()
    def test_self_cycle(self):
        g = PrerequisiteGraph([row('A','A')])
        self.assertEqual(g.cycle_groups(),[['A']])
    def test_audit(self):
        a = self.g.audit()
        self.assertEqual(a['edge_count'],5)
        self.assertEqual(a['core_credits'],'12')
        self.assertEqual(a['bottlenecks'][0]['course_code'],'A')
        self.assertEqual(a['bottlenecks'][0]['affected_required_courses'],3)

if __name__ == '__main__':
    unittest.main()
