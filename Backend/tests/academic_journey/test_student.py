import unittest
from academic_journey.student import prepare_student, PROGRAMS, number
from academic_journey.prerequisite_graph import PrerequisiteGraph


def record(k, score=80, points=3.333, grade='B+', ch=3, eid=1):
    return dict(course_code=k, course_title=k, credit_hours=ch, enrollment_id=eid,
        academic_year='2026/2027',semester='1',enrollment_status='Enrolled',
        recorded_total_score=score,estimated_grade_points=points,estimated_letter_grade=grade)


def context(*records):
    return dict(student={'student_id':'fixture'},periods=[{'records':records}],summary={'estimated_gpa':2.79})


class StudentTests(unittest.TestCase):
    def setUp(self):
        self.g=PrerequisiteGraph([dict(course_code=k,course_title=k,credit_hours=3,
            is_required=True,prerequisites=p) for k,p in [('A','None'),('B','A')]])
    def prep(self,*r,mappings=None):
        return prepare_student(context(*r),self.g,mappings or {})
    def test_no_official_completion(self):
        self.assertEqual(self.prep(record('A'))['confirmed_completed_courses'],[])
    def test_provisional(self):
        self.assertEqual(self.prep(record('A'))['provisional_pass_candidates'],['A'])
    def test_fail(self):
        self.assertEqual(self.prep(record('A',40,0,'F'))['provisional_pass_candidates'],[])
    def test_zero_gpa(self):
        self.assertEqual(self.prep(record('A',40,0,'F'))['estimated_gpa_unrounded'],'0')
    def test_missing(self):
        self.assertIsNone(self.prep(record('A',None,None,None))['estimated_gpa_unrounded'])
    def test_invalid(self):
        self.assertIsNone(self.prep(record('A',101,4,'A'))['estimated_gpa_unrounded'])
    def test_mapping(self):
        self.assertEqual(self.prep(record('OLD'),mappings={'OLD':'A'})['provisional_pass_candidates'],['A'])
    def test_unmapped(self):
        self.assertEqual(self.prep(record('OLD'))['provisional_pass_candidates'],[])
    def test_direct_precedence(self):
        self.assertEqual(self.prep(record('A'),mappings={'A':'B'})['provisional_pass_candidates'],['A'])
    def test_credit_mismatch(self):
        self.assertEqual(self.prep(record('A',ch=2))['provisional_pass_candidates'],[])
    def test_repeat(self):
        c=self.prep(record('A'),record('OLD',eid=2),mappings={'OLD':'A'})
        self.assertEqual(c['ambiguous_repeat_courses'],['A']);self.assertEqual(c['provisional_pass_candidates'],[])
    def test_missing_prerequisite_evidence(self):
        self.assertEqual(self.prep(record('B'))['candidate_missing_prerequisite_evidence'],{'B':['A']})
    def test_weighted_not_rounded(self):
        from decimal import Decimal
        c=self.prep(record('A',points=3.333,ch=3),record('B',points=3.666,ch=2,eid=2))
        self.assertEqual(Decimal(c['estimated_gpa_unrounded']),Decimal('3.4662'))
    def test_empty(self):
        self.assertIsNone(self.prep()['estimated_gpa_unrounded'])
    def test_programs(self):
        self.assertEqual(len(set(PROGRAMS.values())),3);self.assertNotIn('SIM',PROGRAMS)
    def test_nonfinite(self):
        self.assertIsNone(number('NaN'));self.assertIsNone(number('Infinity'));self.assertIsNone(number(True))

if __name__=='__main__': unittest.main()
