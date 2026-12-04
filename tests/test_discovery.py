import csv
import tempfile
import unittest
from pathlib import Path
from openpyxl import Workbook
from discover_employers import build, eligible, hint, REQUIRED

class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        self.row = dict(CASE_NUMBER="TEST-001", VISA_CLASS="H-1B", CASE_STATUS="Certified",
            EMPLOYER_NAME="Example University", EMPLOYER_STATE="WA", SOC_CODE="15-1211",
            JOB_TITLE="Research Systems Analyst", NAICS_CODE="611310", DECISION_DATE="2026-10-01")

    def test_filter(self):
        self.assertTrue(eligible(self.row))
        for change in ({"VISA_CLASS":"E-3"}, {"CASE_STATUS":"Denied"},
                       {"JOB_TITLE":"Professor"}, {"SOC_CODE":"25-1011"}):
            self.assertFalse(eligible({**self.row, **change}))
        self.assertEqual(hint(self.row), "higher_education_naics")

    def test_dedup_and_no_false_confirmation(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "test.xlsx"
            book = Workbook()
            cols = sorted(REQUIRED)
            book.active.append(cols)
            rows = [self.row, self.row, {**self.row, "CASE_NUMBER":"TEST-002",
                    "EMPLOYER_NAME":"Example Software", "NAICS_CODE":"511210"}]
            for row in rows:
                book.active.append([row[c] for c in cols])
            book.save(path)
            result = build([(path, "fixture")], root / "output")
            self.assertEqual(result["matching_certified_lcas"], 2)
            self.assertEqual(result["institution_candidates"], 1)
            with (root / "output/institution_candidates.csv").open() as f:
                records = list(csv.DictReader(f))
            self.assertEqual(records[0]["cap_exempt_status"], "unverified")
            self.assertEqual(records[0]["certified_lca_count"], "1")

if __name__ == "__main__":
    unittest.main()
