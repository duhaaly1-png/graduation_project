import unittest
from decimal import Decimal
from unittest.mock import MagicMock
from notifications.graduation_notifications import build_graduation_notification as build, graduation_notifications

S = 'student'
BASE = dict(student_id=S, program='Data Science & Artificial Intelligence', required_core_courses=40, required_core_credits=120, enrolled_courses=6, enrolled_credits=16)

class GraduationTests(unittest.TestCase):
    def item(self, **changes): return build({**BASE, **changes}, S)[0]
    def test_action(self): self.assertEqual(self.item()['action_target'], 'graduation_progress')
    def test_category(self): self.assertEqual((self.item()['category'], self.item()['source_type'], self.item()['priority']), ('graduation','graduation','low'))
    def test_bilingual(self): self.assertTrue(self.item()['title_ar'] and self.item()['message_ar'])
    def test_counts(self): self.assertIn('40 required core courses (120 credit hours)', self.item()['message_en'])
    def test_enrolled(self): self.assertIn('6 course enrollments (16 credit hours)', self.item()['message_en'])
    def test_no_completion_claim(self): self.assertIn('not verified completed credits', self.item()['message_en'])
    def test_same_key(self): self.assertEqual(self.item()['source_key'], self.item(enrolled_credits=Decimal('16.00'))['source_key'])
    def test_changed_enrollment(self): self.assertNotEqual(self.item()['source_key'], self.item(enrolled_courses=7)['source_key'])
    def test_changed_curriculum(self): self.assertNotEqual(self.item()['source_key'], self.item(required_core_credits=121)['source_key'])
    def test_zero_core(self): self.assertEqual(build({**BASE,'required_core_courses':0},S), [])
    def test_unsupported(self): self.assertEqual(build({**BASE,'program':'unknown'},S), [])
    def test_mismatch(self):
        with self.assertRaises(ValueError): build(BASE,'another')
    def test_invalid_numbers(self):
        for value in (None, True, -1, float('nan'), float('inf')):
            with self.subTest(value=value), self.assertRaises(ValueError): self.item(enrolled_credits=value)
    def test_fractional_count(self):
        with self.assertRaises(ValueError): self.item(enrolled_courses=1.5)
    def test_missing_student(self):
        c=MagicMock(); c.execute.return_value.mappings.return_value.first.return_value=None
        self.assertEqual(graduation_notifications(c,S),[])
    def test_query_path(self):
        c=MagicMock(); a,b,d=MagicMock(),MagicMock(),MagicMock(); c.execute.side_effect=[a,b,d]
        a.mappings.return_value.first.return_value={'department':'Data Science and AI'}
        b.mappings.return_value.one.return_value={k:BASE[k] for k in ('required_core_courses','required_core_credits')}
        d.mappings.return_value.one.return_value={k:BASE[k] for k in ('enrolled_courses','enrolled_credits')}
        self.assertEqual(graduation_notifications(c,S),build(BASE,S))
        self.assertEqual(c.execute.call_args_list[0].args[1],{'student_id':S})
        self.assertEqual(c.execute.call_args_list[2].args[1],{'student_id':S})
        self.assertIn("e.status = 'Enrolled'",str(c.execute.call_args_list[2].args[0]))
