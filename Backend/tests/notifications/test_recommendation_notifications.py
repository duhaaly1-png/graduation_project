import copy
import unittest
from unittest.mock import patch
from notifications.recommendation_notifications import build_recommendation_notification as build, recommendation_notifications


def fixture():
    return dict(student_id='S1', program='Program A', academic_year=1, eligible_courses=2,
                recommendations=[{'course_id':'A', 'score':90},{'course_id':'B','score':80}])

class RecommendationTests(unittest.TestCase):
    def setUp(self): self.data=fixture()
    def key(self, data): return build(data,'S1')[0]['source_key']
    def test_bilingual_target(self):
        n=build(self.data,'S1')[0]
        self.assertEqual((n['category'],n['source_type'],n['action_target'],n['priority']),('recommendation','recommender','course_recommender','low'))
        self.assertTrue(n['title_ar'] and n['message_ar'])
        self.assertIn('2 eligible',n['message_en'])
        self.assertIn('not guaranteed',n['message_en'])
    def test_stability(self): self.assertEqual(self.key(self.data),self.key(copy.deepcopy(self.data)))
    def test_score_only_change(self):
        other=copy.deepcopy(self.data); other['recommendations'][0]['score']=99
        self.assertEqual(self.key(self.data),self.key(other))
    def test_rank_change(self):
        other=copy.deepcopy(self.data); other['recommendations'].reverse()
        self.assertNotEqual(self.key(self.data),self.key(other))
    def test_course_change(self):
        other=copy.deepcopy(self.data); other['recommendations'][0]['course_id']='C'
        self.assertNotEqual(self.key(self.data),self.key(other))
    def test_level_change(self):
        other=copy.deepcopy(self.data); other['academic_year']=2
        self.assertNotEqual(self.key(self.data),self.key(other))
    def test_program_change(self):
        other=copy.deepcopy(self.data); other['program']='Other'
        self.assertNotEqual(self.key(self.data),self.key(other))
    def test_count_change(self):
        other=copy.deepcopy(self.data); other['eligible_courses']=3; other['recommendations'].append({'course_id':'C'})
        self.assertNotEqual(self.key(self.data),self.key(other))
    def test_empty(self):
        self.data.update(eligible_courses=0,recommendations=[])
        self.assertEqual(build(self.data,'S1'),[])
    def test_top_six(self):
        self.data.update(eligible_courses=12,recommendations=[{'course_id':str(i)} for i in range(6)])
        self.assertIn('top 6',build(self.data,'S1')[0]['message_en'])
    def test_wrong_student(self):
        with self.assertRaises(ValueError): build(self.data,'S2')
    def test_bad_count(self):
        self.data['eligible_courses']=99
        with self.assertRaises(ValueError): build(self.data,'S1')
    def test_duplicate_codes(self):
        self.data['recommendations'][1]['course_id']='A'
        with self.assertRaises(ValueError): build(self.data,'S1')
    @patch('notifications.recommendation_notifications.SISCourseRecommender')
    def test_reuse_engine(self, cls):
        cls.return_value.recommend.return_value=self.data
        self.assertEqual(recommendation_notifications('conn','S1'),build(self.data,'S1'))
        cls.return_value.recommend.assert_called_once_with(connection='conn',student_id='S1',top_n=6)
    @patch('notifications.recommendation_notifications.SISCourseRecommender')
    def test_unsupported(self, cls):
        for reason in ('Student curriculum is not mapped','Program curriculum not found'):
            cls.return_value.recommend.side_effect=ValueError(reason)
            self.assertEqual(recommendation_notifications(None,'S1'),[])
    @patch('notifications.recommendation_notifications.SISCourseRecommender')
    def test_unexpected_error(self, cls):
        cls.return_value.recommend.side_effect=ValueError('Grading scale is unavailable')
        with self.assertRaises(ValueError): recommendation_notifications(None,'S1')

if __name__=='__main__': unittest.main()
