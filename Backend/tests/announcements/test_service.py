import unittest
from unittest.mock import patch, MagicMock
from fastapi import HTTPException
from announcements import service as s

class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.conn=MagicMock()
    def reject(self, status, func, *args):
        with self.assertRaises(HTTPException) as error: func(*args)
        self.assertEqual(error.exception.status_code,status)
    def test_missing_identity(self):
        self.reject(401,s.authorize,self.conn,{},'student')
    def test_wrong_role(self):
        self.reject(403,s.authorize,self.conn,{'sub':'a','role':'student'},'instructor')
        self.conn.execute.assert_not_called()
    @patch.object(s,'one',return_value=None)
    def test_inactive_account(self,m):
        self.reject(401,s.authorize,self.conn,{'sub':'a','role':'student'},'student')
    @patch.object(s,'one',side_effect=[{'role':'instructor'},None])
    def test_unmapped_instructor(self,m):
        self.reject(403,s.authorize,self.conn,{'sub':'a','role':'instructor'},'instructor')
    @patch.object(s,'one',side_effect=[{'role':'instructor'},{'instructor_id':'i'}])
    def test_mapping(self,m):
        self.assertEqual(s.authorize(self.conn,{'sub':'a','role':'instructor'},'instructor'),('a','i'))
    @patch.object(s,'assignments',return_value=[{'section_id':'S','course_id':'C','timetable_id':'T'}])
    def test_valid_audience(self,m):
        s.validate_audience(self.conn,'i','T','C',['S'])
    @patch.object(s,'assignments',return_value=[{'section_id':'S','course_id':'C','timetable_id':'T'}])
    def test_wrong_course(self,m):
        self.reject(403,s.validate_audience,self.conn,'i','T','X',['S'])
    @patch.object(s,'assignments',return_value=[{'section_id':'S','course_id':'C','timetable_id':'T'}])
    def test_wrong_period(self,m):
        self.reject(403,s.validate_audience,self.conn,'i','X','C',['S'])
    @patch.object(s,'assignments',return_value=[{'section_id':'S','course_id':'C','timetable_id':'T'}])
    def test_mixed_audience(self,m):
        self.reject(403,s.validate_audience,self.conn,'i','T','C',['S','X'])
    def test_duplicate_audience(self):
        self.reject(422,s.validate_audience,self.conn,'i','T','C',['S','S'])
    def test_empty_audience(self):
        self.reject(422,s.validate_audience,self.conn,'i','T','C',[])
    @patch.object(s,'one',return_value=None)
    def test_other_author_hidden(self,m):
        self.reject(404,s.owner_post,self.conn,'other',1,True)
    @patch.object(s,'one',return_value=None)
    def test_invisible_post(self,m):
        self.reject(404,s.student_post,self.conn,'student',1)
        self.assertIn("p.status='published'",m.call_args.args[1])
        self.assertIn("e.status='Enrolled'",m.call_args.args[1])
    @patch.object(s,'owner_post',return_value={'status':'withdrawn'})
    def test_no_republish(self,m):
        self.reject(409,s.transition,self.conn,'u','i',1,'publish')
    @patch.object(s,'owner_post',return_value={'status':'draft'})
    def test_no_withdraw_draft(self,m):
        self.reject(409,s.transition,self.conn,'u','i',1,'withdraw')
    @patch.object(s,'owner_post',return_value={'status':'published'})
    def test_publish_idempotent(self,m):
        self.assertEqual(s.transition(self.conn,'u','i',1,'publish')['status'],'published')
        self.conn.execute.assert_not_called()
    @patch.object(s,'owner_post',return_value={'status':'withdrawn'})
    def test_no_edit_withdrawn(self,m):
        self.reject(409,s.edit_post,self.conn,'u','i',1,{'title':'x'})

if __name__=='__main__': unittest.main()
