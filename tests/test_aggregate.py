import unittest
from collect_jobs import parse_michigan_feed, job_record, scan_greenhouse
from discover_aggregate import select
from unittest.mock import patch

class SourceTests(unittest.TestCase):
    def test_feed(self):
        self.assertEqual(parse_michigan_feed(b"<rss><channel><item><title>Systems Analyst</title><link>https://careers.umich.edu/job_detail/1/x</link></item></channel></rss>")[0][0],"Systems Analyst")
        with self.assertRaises(ValueError):
            parse_michigan_feed(b"<html/>")
    def test_aggregate_is_not_technical(self):
        base={"employer_name":"Example University","employer_state":"MI","top_job_title":"Professor","lca_certified_total":"7","visa_classes":"E-3 Australian; H-1B"}
        r=select([base])[0]
        self.assertFalse(r["top_title_match"])
        self.assertNotIn("certified_lca_count",r)
    def test_greenhouse(self):
        s={"name":"Test","policy":"https://example.org","policy_note":"Generic policy","board":"test"}
        data={"jobs":[{"title":"Systems Analyst","content":"SQL and API support","absolute_url":"https://example.org/job","updated_at":"2026-12-01"},{"title":"Systems Analyst","content":"SQL. Visa sponsorship is not available.","absolute_url":"https://example.org/no"}]}
        with patch("collect_jobs.json_request",return_value=data):
            found=scan_greenhouse(None,s)
        self.assertEqual(len(found),1)
        self.assertEqual(found[0]["posted_at"],"")
        self.assertIn("Unconfirmed",found[0]["sponsorship_status"])
