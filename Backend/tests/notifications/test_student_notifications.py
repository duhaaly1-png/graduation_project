import unittest
from decimal import Decimal
from notifications.student_notifications import build_notifications, valid_score


def results(scores, semester='1', year='2026/2027'):
    return {'periods': [{'academic_year': year, 'semester': semester,
                         'records': [{'enrollment_id': i+1, 'recorded_total_score': s}
                                     for i, s in enumerate(scores)]}]}


class NotificationTests(unittest.TestCase):
    def test_empty_periods(self):
        self.assertEqual(build_notifications({'periods': []}), [])

    def test_missing(self):
        self.assertEqual(build_notifications(results([None, None])), [])

    def test_invalid(self):
        for n in (True, -1, 101, 'NaN', 'Infinity', 'bad', None):
            self.assertIsNone(valid_score(n))
        self.assertEqual(build_notifications(results([-1, 101, 'NaN'])), [])

    def test_zero(self):
        self.assertEqual(valid_score(0), Decimal('0'))
        self.assertEqual(len(build_notifications(results([0]))), 2)

    def test_hundred(self):
        self.assertEqual(valid_score(100), Decimal('100'))
        self.assertEqual(len(build_notifications(results([100]))), 1)

    def test_threshold(self):
        self.assertEqual(len(build_notifications(results([70]))), 1)
        self.assertEqual(len(build_notifications(results([69.99]))), 2)

    def test_sample(self):
        items = build_notifications(results([91.3,81.7,66.7,68,65.3,64]))
        self.assertEqual(len(items), 2)
        self.assertIn('6 course record(s)', items[0]['message_en'])
        self.assertIn('4 of your recorded', items[1]['message_en'])

    def test_dedup_keys(self):
        a = results([91.3, 64])
        self.assertEqual(build_notifications(a), build_notifications(a))
        a['periods'][0]['records'].reverse()
        self.assertEqual(build_notifications(a), build_notifications(results([91.3, 64])))

    def test_equivalent_scores(self):
        self.assertEqual(build_notifications(results([64])), build_notifications(results(['64.00'])))

    def test_score_change(self):
        a, b = build_notifications(results([64])), build_notifications(results([65]))
        self.assertNotEqual(a[0]['source_key'], b[0]['source_key'])
        self.assertNotEqual(a[1]['source_key'], b[1]['source_key'])

    def test_period_change(self):
        self.assertNotEqual(build_notifications(results([64]))[0]['source_key'],
                            build_notifications(results([64], '3'))[0]['source_key'])

    def test_multiple_periods(self):
        r = results([64])
        r['periods'] += results([90], 'Fall')['periods']
        self.assertEqual(len(build_notifications(r)), 3)

    def test_language_and_actions(self):
        items = build_notifications(results([64]))
        self.assertEqual([i['action_target'] for i in items], ['results', 'academic_analytics'])
        for item in items:
            for field in ('title_en','title_ar','message_en','message_ar'):
                self.assertTrue(item[field].strip())
            self.assertLessEqual(len(item['source_key']), 255)
            self.assertEqual(item['priority'], 'normal')

    def test_not_official(self):
        a, b = build_notifications(results([64]))
        self.assertIn('not officially finalized', a['message_en'])
        self.assertIn('not an official academic warning', b['message_en'])

    def test_missing_not_low(self):
        items = build_notifications(results([90,None]))
        self.assertEqual(len(items), 1)
        self.assertIn('1 course record(s)', items[0]['message_en'])


if __name__ == '__main__':
    unittest.main()
