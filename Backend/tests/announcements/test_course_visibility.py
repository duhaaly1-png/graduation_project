"""SQL predicate checks using an isolated SQLite fixture; no production data."""
import unittest
from unittest.mock import MagicMock, patch
from sqlalchemy import create_engine, text
from fastapi import HTTPException
from announcements import service as s

class CourseVisibilityTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite://')
        self.c=self.engine.connect()
        for schema in ('public','smart_timetable'):
            self.c.exec_driver_sql(f"ATTACH DATABASE ':memory:' AS {schema}")
        for sql in (
            'CREATE TABLE public.students (student_id text primary key)',
            'CREATE TABLE public.courses (course_id text primary key)',
            'CREATE TABLE public.enrollments (student_id text, course_id text, academic_year text, semester text, status text)',
            'CREATE TABLE public.announcement_posts (post_id integer primary key, course_id text, timetable_id text, status text)',
            'CREATE TABLE smart_timetable.published_timetables (timetable_id text primary key, academic_year text, semester text, status text)',
            "INSERT INTO public.courses VALUES ('C'),('X')",
            "INSERT INTO smart_timetable.published_timetables VALUES ('T','2026-2027','Fall 2026','Published'),('D','2026-2027','Fall 2026','Draft')",
            "INSERT INTO public.announcement_posts VALUES (1,'C','T','published'),(2,'C','T','draft'),(3,'C','T','withdrawn'),(4,'C','D','published')",
            "INSERT INTO public.students VALUES ('A'),('B'),('N'),('Y'),('D'),('X'),('S'),('F'),('W'),('Z')",
            "INSERT INTO public.enrollments VALUES ('A','C','2026/2027','1','Enrolled'),('B','C','2026/2027','3','Enrolled'),('N','C','2026-2027','5','Enrolled'),('Y','C','2025/2026','1','Enrolled'),('D','C','2026/2027','1','Dropped'),('X','X','2026/2027','1','Enrolled'),('S','C','2026/2027','2','Enrolled'),('F','C','2026/2027','Fall','Enrolled'),('W','C','2026/2027','Fall 2025','Enrolled'),('Z','C','2026/2027','7','Enrolled'),('A','C','2026/2027','1','Enrolled')",
        ): self.c.exec_driver_sql(sql)
    def tearDown(self):
        self.c.close(); self.engine.dispose()
    def visible(self,uid,pid=1):
        return bool(self.c.execute(text('SELECT 1 FROM public.announcement_posts p JOIN smart_timetable.published_timetables pt ON pt.timetable_id=p.timetable_id WHERE '+s.VISIBLE+' AND p.post_id=:pid'),dict(uid=uid,pid=pid)).first())
    def test_all_fall_enrollments(self):
        for uid in ('A','B','N','F','Z'): self.assertTrue(self.visible(uid),uid)
    def test_no_section_dependency(self):
        self.assertNotIn('section',s.VISIBLE.lower()); self.assertTrue(self.visible('N'))
    def test_other_course(self): self.assertFalse(self.visible('X'))
    def test_other_year(self): self.assertFalse(self.visible('Y'))
    def test_other_semester(self): self.assertFalse(self.visible('S'))
    def test_wrong_dated_term(self): self.assertFalse(self.visible('W'))
    def test_dropped(self): self.assertFalse(self.visible('D'))
    def test_drop_after_publication(self):
        self.c.exec_driver_sql("UPDATE public.enrollments SET status='Dropped' WHERE student_id='B'")
        self.assertFalse(self.visible('B')); self.assertNotIn('B',s.course_recipients(self.c,1))
    def test_draft_and_withdrawn(self):
        for pid in (2,3,4):
            self.assertFalse(self.visible('A',pid)); self.assertEqual(s.course_recipients(self.c,pid),[])
    def test_recipient_dedup_and_shared_rule(self):
        expected=['A','B','F','N','Z']
        self.assertEqual(s.course_recipients(self.c,1),expected)
        self.assertEqual(s.enrollment_candidates(self.c,'C','T'),expected)
        self.assertEqual([u for u in ('A','B','D','F','N','S','W','X','Y','Z') if self.visible(u)],expected)
    @patch.object(s,'assignments',return_value=[dict(section_id='S2',course_id='C',timetable_id='T'),dict(section_id='S1',course_id='C',timetable_id='T')])
    def test_course_authorization(self,m):
        self.assertEqual(s.course_assignment_sections(self.c,'i','T','C'),['S1','S2'])
        for t,c in [('T','X'),('OTHER','C')]:
            with self.assertRaises(HTTPException) as error: s.course_assignment_sections(self.c,'i',t,c)
            self.assertEqual(error.exception.status_code,403)
    @patch.object(s,'owner_post',return_value={'post_id':10})
    @patch.object(s,'one',return_value={'post_id':10})
    @patch.object(s,'assignments',return_value=[dict(section_id='S1',course_id='C',timetable_id='T'),dict(section_id='S2',course_id='C',timetable_id='T')])
    def test_create_without_sections(self,*m):
        c=MagicMock(); data=dict(course_id='C',timetable_id='T',title='Test',content='Test',is_important=False,is_pinned=False,notify_students=True)
        self.assertEqual(s.create_post(c,'u','i',data)['post_id'],10)
        self.assertEqual([x.args[1]['sid'] for x in c.execute.call_args_list],['S1','S2'])
