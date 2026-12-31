import unittest
from sqlalchemy import create_engine, text
from notifications.timetable_notifications import build_timetable_notification, timetable_notifications

P = dict(timetable_id='T1', academic_year='2026-2027', semester='Fall 2026', constraint_audit_passed=1)
S = dict(course_id='C1', session_type='Lecture', slot_id='SUN-P1', room_id='R1', instructor_id='I1', day_of_week='Sunday', start_time='08:30', end_time='10:30')

class Rules(unittest.TestCase):
    def test_no_publication(self): self.assertEqual(build_timetable_notification(None, [S]), [])
    def test_no_audit(self): self.assertEqual(build_timetable_notification(dict(P, constraint_audit_passed=0), [S]), [])
    def test_no_sessions(self): self.assertEqual(build_timetable_notification(P, []), [])
    def test_bilingual_action(self):
        n, = build_timetable_notification(P, [S])
        self.assertEqual((n['category'], n['source_type'], n['action_target'], n['priority']), ('schedule','timetable','smart_timetable','normal'))
        self.assertTrue(n['title_ar'] and n['message_ar'])
        self.assertIn('Fall 2026', n['message_en'])
        self.assertLess(len(n['source_key']), 255)
    def test_duplicate_order(self):
        other = dict(S, slot_id='MON-P1')
        self.assertEqual(build_timetable_notification(P,[S,other]), build_timetable_notification(P,[other,S,S]))
    def test_room_change(self): self.assertNotEqual(build_timetable_notification(P,[S]), build_timetable_notification(P,[dict(S,room_id='R2')]))
    def test_time_change(self): self.assertNotEqual(build_timetable_notification(P,[S]), build_timetable_notification(P,[dict(S,start_time='09:00')]))
    def test_instructor_change(self): self.assertNotEqual(build_timetable_notification(P,[S]), build_timetable_notification(P,[dict(S,instructor_id=None)]))
    def test_publication_id_change(self): self.assertNotEqual(build_timetable_notification(P,[S]), build_timetable_notification(dict(P,timetable_id='T2'),[S]))
    def test_invalid_period(self): self.assertEqual(build_timetable_notification(dict(P,semester=''),[S]), [])

class QueryTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://')
        self.conn = self.engine.connect()
        self.conn.exec_driver_sql("ATTACH DATABASE ':memory:' AS smart_timetable")
        for sql in [
            'CREATE TABLE published_timetables(timetable_id text, academic_year text, semester text, constraint_audit_passed integer, status text, published_at text)',
            'CREATE TABLE course_registrations(student_id text, section_id text, status text)',
            'CREATE TABLE course_sections(section_id text, course_id text)',
            'CREATE TABLE timetable_sessions(section_id text, timetable_id text, session_type text, slot_id text, room_id text, instructor_id text)',
            'CREATE TABLE time_slots(slot_id text, day_of_week text, start_time text, end_time text)']:
            self.conn.exec_driver_sql(sql.replace('CREATE TABLE ', 'CREATE TABLE smart_timetable.'))
        for table, values in [
            ('published_timetables', "('T1','2026-2027','Fall 2026',1,'Published','2026-11-23'),('OLD','2025-2026','Fall 2025',1,'Published','2025-11-23'),('DRAFT','2027-2028','Fall 2027',1,'Draft','2027-11-23')"),
            ('course_registrations', "('A','S1','Registered'),('A','S1','Registered'),('A','S2','Dropped'),('B','S2','Registered'),('C','S3','Registered')"),
            ('course_sections', "('S1','C1'),('S2','C2'),('S3','C3')"),
            ('timetable_sessions', "('S1','T1','Lecture','SUN-P1','R1','I1'),('S2','T1','Lecture','SUN-P1','R2','I2'),('S3','OLD','Lecture','SUN-P1','R3','I3'),('S1','OLD','Lecture','SUN-P1','R4','I4')"),
            ('time_slots', "('SUN-P1','Sunday','08:30','10:30')")]:
            self.conn.exec_driver_sql('INSERT INTO smart_timetable.' + table + ' VALUES ' + values)
    def tearDown(self):
        self.conn.close(); self.engine.dispose()
    def test_student_scope_and_active_registrations(self):
        self.assertEqual(timetable_notifications(self.conn,'A'), build_timetable_notification(P,[S]))
        self.assertNotEqual(timetable_notifications(self.conn,'A'), timetable_notifications(self.conn,'B'))
    def test_no_current_registered_session(self): self.assertEqual(timetable_notifications(self.conn,'C'),[])
    def test_unknown_student(self): self.assertEqual(timetable_notifications(self.conn,'unknown'),[])
    def test_latest_audit_failure_no_fallback(self):
        self.conn.exec_driver_sql("UPDATE smart_timetable.published_timetables SET constraint_audit_passed=0 WHERE timetable_id='T1'")
        self.assertEqual(timetable_notifications(self.conn,'A'),[])
    def test_student_id_is_bound(self): self.assertEqual(timetable_notifications(self.conn,"A' OR 1=1 --"),[])

if __name__ == '__main__': unittest.main()
