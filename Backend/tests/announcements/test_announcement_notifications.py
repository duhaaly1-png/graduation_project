"""A5 local tests: publication orchestration and actual SQL on an isolated fixture."""
import unittest
from unittest.mock import MagicMock, patch
from fastapi import HTTPException
from sqlalchemy import text
from announcements import notification_bridge as b
from notifications import student_notifications as n
from tests.announcements import test_course_visibility as cv


def post(**changes):
    return dict(dict(post_id=1,status='published',notify_students=True,is_important=False),**changes)

class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.c=MagicMock()
    def test_bilingual_candidate_and_priority(self):
        item=b.candidate(post(is_important=True))
        self.assertEqual((item['category'],item['priority'],item['source_type'],item['action_target'],item['source_key']),('course','high','instructor','announcements','announcement:v1:1'))
        self.assertTrue(any('\u0600'<=x<='\u06ff' for x in item['title_ar']))
        self.assertTrue(any('\u0600'<=x<='\u06ff' for x in item['message_ar']))
        self.assertEqual(b.candidate(post())['priority'],'normal')
    @patch.object(n,'persist_notifications')
    @patch.object(b.s,'course_recipients',return_value=['A','B'])
    @patch.object(b.s,'transition',return_value=post())
    @patch.object(b.s,'owner_post',return_value={'status':'draft'})
    def test_publish_all_recipients_same_connection(self,owner,transition,recipients,persist):
        self.assertEqual(b.publish(self.c,'u','i',1),post())
        owner.assert_called_once_with(self.c,'u',1,lock=True)
        transition.assert_called_once_with(self.c,'u','i',1,'publish')
        self.assertEqual([call.args[:2] for call in persist.call_args_list],[(self.c,'A'),(self.c,'B')])
    @patch.object(n,'persist_notifications')
    @patch.object(b.s,'course_recipients')
    @patch.object(b.s,'transition',return_value=post(notify_students=False))
    @patch.object(b.s,'owner_post',return_value={'status':'draft'})
    def test_opt_out(self,owner,transition,recipients,persist):
        b.publish(self.c,'u','i',1); recipients.assert_not_called(); persist.assert_not_called()
    @patch.object(n,'persist_notifications')
    @patch.object(b.s,'course_recipients')
    @patch.object(b.s,'transition',return_value=post())
    @patch.object(b.s,'owner_post',return_value={'status':'published'})
    def test_retry_does_not_notify_late_enrollees(self,owner,transition,recipients,persist):
        b.publish(self.c,'u','i',1); recipients.assert_not_called(); persist.assert_not_called()
    @patch.object(n,'persist_notifications')
    @patch.object(b.s,'course_recipients')
    @patch.object(b.s,'transition',side_effect=HTTPException(403,'Denied'))
    @patch.object(b.s,'owner_post',return_value={'status':'draft'})
    def test_failed_publication_no_notifications(self,owner,transition,recipients,persist):
        with self.assertRaises(HTTPException): b.publish(self.c,'u','i',1)
        recipients.assert_not_called(); persist.assert_not_called()
    @patch.object(n,'persist_notifications',side_effect=RuntimeError('DB failure'))
    @patch.object(b.s,'course_recipients',return_value=['A'])
    @patch.object(b.s,'transition',return_value=post())
    @patch.object(b.s,'owner_post',return_value={'status':'draft'})
    def test_notification_error_propagates(self,*m):
        with self.assertRaises(RuntimeError): b.publish(self.c,'u','i',1)
    def test_navigation_does_not_leak_source_key(self):
        for key in ['announcement:v1:0','announcement:v1:01','announcement:v1:bad','announcement:v1:9223372036854775808','announcement:v1:١']:
            self.assertEqual(b.with_navigation(dict(source_key=key,action_target='announcements',source_type='instructor')),dict(action_target='announcements',source_type='instructor'))
        self.assertEqual(b.with_navigation(b.candidate(post()))['action_post_id'],1)
        self.assertNotIn('source_key',b.with_navigation(b.candidate(post())))

class NotificationSQLTests(unittest.TestCase):
    def setUp(self):
        self.fixture=cv.CourseVisibilityTests(); self.fixture.setUp(); self.c=self.fixture.c
        self.c.exec_driver_sql('''CREATE TABLE public.student_notifications (
            notification_id INTEGER PRIMARY KEY, student_id TEXT, category TEXT, priority TEXT,
            title_en TEXT, title_ar TEXT, message_en TEXT, message_ar TEXT, action_target TEXT,
            source_type TEXT, source_key TEXT, is_read BOOLEAN DEFAULT FALSE,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP, read_at TEXT,
            UNIQUE(student_id,source_type,source_key))''')
        self.item=b.candidate(post())
        self.legacy=dict(self.item,category='results',source_type='results',source_key='old',action_target='results')
    def tearDown(self): self.fixture.tearDown()
    def test_actual_recipients_and_dedup(self):
        for sid in b.s.course_recipients(self.c,1):
            self.assertEqual(n.persist_notifications(self.c,sid,[self.item]),1)
            self.assertEqual(n.persist_notifications(self.c,sid,[self.item]),0)
        for sid in ['A','B','F','N','Z']:
            self.assertEqual(n.notification_counts(self.c,sid)['unread_count'],1)
            self.assertEqual(n.list_notifications(self.c,sid)['notifications'][0]['action_post_id'],1)
        for sid in ['D','S','Y','X','W']:
            self.assertEqual(n.notification_counts(self.c,sid)['total_count'],0)
    def test_filters_counts_and_mark_read(self):
        n.persist_notifications(self.c,'A',[self.item,self.legacy])
        item=n.list_notifications(self.c,'A',category='course')['notifications'][0]
        self.assertEqual(n.mark_read(self.c,'A',item['notification_id'])['is_read'],1)
        self.assertEqual(n.notification_counts(self.c,'A')['unread_count'],1)
        self.assertEqual(n.list_notifications(self.c,'A',status='read',category='course')['filtered_count'],1)
        self.assertEqual(n.list_notifications(self.c,'A',status='unread',category='course')['filtered_count'],0)
        self.assertIsNone(n.mark_read(self.c,'B',item['notification_id']))
        self.assertEqual(n.mark_all_read(self.c,'A'),1)
        self.assertEqual(n.notification_counts(self.c,'A')['unread_count'],0)
    def test_withdrawn_hidden_not_deleted(self):
        n.persist_notifications(self.c,'A',[self.item,self.legacy])
        item=n.list_notifications(self.c,'A',category='course')['notifications'][0]
        self.c.exec_driver_sql("UPDATE public.announcement_posts SET status='withdrawn' WHERE post_id=1")
        self.assertEqual(n.notification_counts(self.c,'A')['total_count'],1)
        self.assertEqual(n.list_notifications(self.c,'A',category='course')['notifications'],[])
        self.assertIsNone(n.mark_read(self.c,'A',item['notification_id']))
        self.assertEqual(n.mark_all_read(self.c,'A'),1)
        self.assertEqual(self.c.execute(text('SELECT COUNT(*) FROM public.student_notifications')).scalar_one(),2)
    def test_dropped_enrollment_hides_alert(self):
        n.persist_notifications(self.c,'A',[self.item])
        self.c.exec_driver_sql("UPDATE public.enrollments SET status='Dropped' WHERE student_id='A'")
        self.assertEqual(n.list_notifications(self.c,'A')['total_count'],0)
    def test_invalid_or_wrong_recipient_hidden(self):
        n.persist_notifications(self.c,'D',[self.item]); n.persist_notifications(self.c,'A',[dict(self.item,source_key='bad')])
        self.assertEqual(n.list_notifications(self.c,'D')['filtered_count'],0)
        self.assertEqual(n.list_notifications(self.c,'A')['filtered_count'],0)
    def test_existing_notification_shape_unchanged(self):
        n.persist_notifications(self.c,'A',[self.legacy])
        row=n.list_notifications(self.c,'A')['notifications'][0]
        self.assertEqual(row['action_target'],'results')
        self.assertNotIn('source_key',row); self.assertNotIn('action_post_id',row)
