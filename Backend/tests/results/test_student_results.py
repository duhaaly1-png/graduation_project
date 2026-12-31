"""Synthetic unit tests only; no database connection or credentials required."""
import unittest
from decimal import Decimal
from results.student_results import SISStudentResults, _validate_scale, _grade, _record, _summary


def scale():
    bounds = [0,50,53,56,60,65,70,75,80,85,90,100]
    letters = ['F','D','D+','C-','C','C+','B-','B','B+','A-','A']
    points = ['0','1','1.333','1.666','2','2.333','2.666','3','3.333','3.666','4']
    return [dict(min_percentage=lo,max_percentage=hi,letter_grade=letter,
                 grade_points=point,equivalent_grade='test')
            for lo,hi,letter,point in zip(bounds,bounds[1:],letters,points)]


def row(i=1, score=91.3, credits=3, semester='1', **overrides):
    r = dict(enrollment_id=i, academic_year='2026/2027', semester=semester,
             status='Enrolled', course_id=str(i), course_name='Test course',
             credit_hours=credits, quizzes=None, assignments=None, midterm=None,
             final_exam=None, total_score=None, source_total_score=score)
    r.update(overrides)
    return r


class Cursor:
    def __init__(self, conn): self.conn = conn
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def execute(self, sql, params):
        self.conn.calls.append((sql,params))
        assert sql.strip().upper().startswith('SELECT')
        self.rows = self.conn.batches.pop(0)
        self.description = [(k,) for k in self.rows[0]] if self.rows else []
    def fetchall(self): return self.rows


class Connection:
    def __init__(self, batches): self.batches=list(batches); self.calls=[]
    def cursor(self): return Cursor(self)


class ResultsTests(unittest.TestCase):
    def setUp(self): self.bands=_validate_scale(scale())
    def record(self, **kw): return _record(row(**kw),self.bands)
    def test_grade_boundaries(self):
        for x,l in zip([0,50,53,56,60,65,70,75,80,85,90,100],
                       ['F','D','D+','C-','C','C+','B-','B','B+','A-','A','A']):
            with self.subTest(x=x): self.assertEqual(_grade(Decimal(x),self.bands)[0],l)
    def test_below_boundary(self): self.assertEqual(_grade(Decimal('89.99'),self.bands)[0],'A-')
    def test_source_priority(self): self.assertEqual(self.record(score=81.7,total_score=50)['recorded_total_score'],81.7)
    def test_calculated_fallback(self): self.assertEqual(self.record(score=None,total_score=88)['score_source'],'total_score')
    def test_missing(self): self.assertIsNone(self.record(score=None)['estimated_letter_grade'])
    def test_zero(self): self.assertEqual(self.record(score=0)['estimated_letter_grade'],'F')
    def test_invalid(self):
        for x in [-1,101,'NaN','Infinity','invalid']:
            with self.subTest(x=x): self.assertEqual(self.record(score=x,total_score=88)['result_status'],'invalid_score')
    def test_null_marks(self): self.assertIsNone(self.record()['quizzes'])
    def test_zero_marks(self): self.assertEqual(self.record(quizzes=0)['quizzes'],0)
    def test_official_false(self): self.assertFalse(self.record()['is_official_final_grade'])
    def test_known_sample(self):
        records=[self.record(score=s,credits=c) for s,c in [(91.3,3),(81.7,3),(66.7,3),(68,3),(65.3,2),(64,2)]]
        summary=_summary(records)
        self.assertEqual(summary['estimated_gpa'],2.79)
        self.assertEqual(summary['average_recorded_score'],72.83)
        self.assertEqual(summary['total_credit_hours'],16)
        self.assertIsNone(summary['official_gpa'])
    def test_missing_excluded(self):
        s=_summary([self.record(score=90,credits=3),self.record(score=None,credits=3)])
        self.assertEqual(s['estimated_gpa'],4)
        self.assertEqual(s['gpa_eligible_credit_hours'],3)
        self.assertEqual(s['missing_or_invalid_score_count'],1)
    def test_zero_credits(self): self.assertIsNone(_summary([self.record(credits=0)])['estimated_gpa'])
    def test_empty(self): self.assertIsNone(_summary([])['estimated_gpa'])
    def test_scale_gap(self):
        rows=scale(); rows[1]['min_percentage']=51
        with self.assertRaises(ValueError): _validate_scale(rows)
    def test_scale_overlap(self):
        rows=scale(); rows[1]['min_percentage']=49
        with self.assertRaises(ValueError): _validate_scale(rows)
    def test_periods(self):
        c=Connection([[{'student_id':'test'}],scale(),[row(1,semester='3'),row(2,semester='Fall')]])
        result=SISStudentResults().get_results(c,'test')
        self.assertEqual([p['semester'] for p in result['periods']],['3','Fall'])
        self.assertEqual(c.calls[0][1],('test',)); self.assertEqual(c.calls[2][1],('test',))
        self.assertIsNone(result['official_cumulative_gpa'])
    def test_unknown_student(self):
        with self.assertRaises(LookupError): SISStudentResults().get_results(Connection([[]]),'missing')
    def test_no_enrollments(self):
        result=SISStudentResults().get_results(Connection([[{'student_id':'test'}],scale(),[]]),'test')
        self.assertEqual(result['periods'],[])
    def test_duplicate_enrollment(self):
        with self.assertRaises(ValueError): SISStudentResults().get_results(Connection([[{'student_id':'test'}],scale(),[row(),row()]]),'test')


if __name__ == '__main__': unittest.main(verbosity=2)
