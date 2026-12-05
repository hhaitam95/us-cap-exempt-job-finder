import unittest
from collect_jobs import classify

class JobsTest(unittest.TestCase):
    def test_match(self):
        self.assertIn("SQL",classify("Business Systems Analyst","SQL and API troubleshooting"))
    def test_reject(self):
        self.assertIsNone(classify("Systems Analyst","SQL. Visa sponsorship is not available."))
        self.assertIsNone(classify("Senior Systems Analyst","SQL and API troubleshooting"))
        self.assertIsNone(classify("Research Nurse","SQL"))
    def test_no_guarantee(self):
        self.assertTrue(classify("Application Support Engineer","Linux, APIs and SQL. Equal opportunity employer."))
