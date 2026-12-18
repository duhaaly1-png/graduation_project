import unittest
from decimal import Decimal
from unittest.mock import MagicMock
from academic_journey.workload import WorkloadPolicy


class WorkloadTests(unittest.TestCase):
    def setUp(self):
        self.policy = WorkloadPolicy('2.000', '3.333', 12, 18, 21, 'test policy')

    def test_boundaries(self):
        for gpa, cap, eligible in [('0',12,False),('1.999999',12,False),
                ('2',18,False),('2.001',18,False),('3.333',18,False),
                ('3.333001',18,True),('4',18,True)]:
            with self.subTest(gpa=gpa):
                result = self.policy.evaluate(gpa)
                self.assertEqual(result['planning_credit_limit'], cap)
                self.assertEqual(result['extended_eligible'], eligible)

    def test_extended_opt_in(self):
        self.assertEqual(self.policy.evaluate('3.334', request_extended=True)['planning_credit_limit'],21)

    def test_extended_not_automatic(self):
        self.assertEqual(self.policy.evaluate('3.9')['planning_credit_limit'],18)

    def test_extended_denied_at_boundary(self):
        self.assertFalse(self.policy.evaluate('3.333', request_extended=True)['extended_granted'])

    def test_extended_denied_half_load(self):
        self.assertEqual(self.policy.evaluate('1.5', request_extended=True)['planning_credit_limit'],12)

    def test_unknown_gpa(self):
        self.assertIsNone(self.policy.evaluate(None, request_extended=True)['planning_credit_limit'])

    def test_estimated_planning_only(self):
        self.assertTrue(self.policy.evaluate('2.79')['planning_only'])
        self.assertFalse(self.policy.evaluate('2.79')['registration_authorized'])

    def test_official_source_not_registration_authorization(self):
        self.assertFalse(self.policy.evaluate('4', gpa_source='official')['registration_authorized'])

    def test_invalid_gpas(self):
        for value in ('NaN','Infinity','-Infinity','-0.01','4.01','abc',True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.policy.evaluate(value)

    def test_invalid_request(self):
        with self.assertRaises(ValueError):
            self.policy.evaluate('3.7', request_extended='true')

    def test_invalid_source(self):
        with self.assertRaises(ValueError):
            self.policy.evaluate('3.7', gpa_source='unknown')

    def test_configurable_thresholds(self):
        policy = WorkloadPolicy('2.1','3.5',10,17,20,'test policy')
        self.assertEqual(policy.evaluate('2.05')['planning_credit_limit'],10)
        self.assertEqual(policy.evaluate('3.6',request_extended=True)['planning_credit_limit'],20)

    def test_invalid_policy_thresholds(self):
        with self.assertRaises(ValueError):
            WorkloadPolicy('3.5','2',12,18,21,'test')

    def test_invalid_policy_limits(self):
        with self.assertRaises(ValueError):
            WorkloadPolicy('2','3.333',18,12,21,'test')

    def test_load_policy(self):
        conn = MagicMock()
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = (Decimal('2'),Decimal('3.333'),12,18,21,'database')
        loaded = WorkloadPolicy.load(conn)
        self.assertEqual(loaded.evaluate('2.79')['planning_credit_limit'],18)
        cursor.execute.assert_called_once()
        self.assertEqual(cursor.execute.call_args.args[1],('undergraduate',))

    def test_missing_database_policy(self):
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value.fetchone.return_value = None
        with self.assertRaises(LookupError):
            WorkloadPolicy.load(conn)


if __name__ == '__main__':
    unittest.main()
