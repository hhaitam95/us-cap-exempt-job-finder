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

class RateLimitTest(unittest.TestCase):
    def request(self, retry_after, codes):
        from unittest.mock import Mock, patch
        from requests import Response
        from collect_jobs import json_request
        session = Mock()
        responses = []
        for status in codes:
            response = Response()
            response.status_code = status
            response.headers["Retry-After"] = retry_after
            response._content = b'{"jobs":[]}'
            responses.append(response)
        session.request.side_effect = responses
        with patch("collect_jobs.time.sleep") as sleep:
            result = json_request(session, "POST", "https://example.org/jobs", json={"offset": 0})
        return result, sleep, session

    def test_short_delay_retries_same_search(self):
        result, sleep, session = self.request("7", [429, 200])
        self.assertEqual(result, {"jobs": []})
        sleep.assert_called_once_with(7)
        self.assertEqual(session.request.call_args_list[0], session.request.call_args_list[1])

    def test_long_delay_and_repeated_limit_stop(self):
        from requests import HTTPError
        for delay, codes in [("300", [429]), ("2", [429, 429])]:
            with self.subTest(delay=delay), self.assertRaises(HTTPError):
                self.request(delay, codes)

class MichiganVacancyTest(unittest.TestCase):
    def test_published_leads_require_current_dates_and_matching_apply_link(self):
        from unittest.mock import Mock, patch
        from collect_jobs import scan_michigan
        entries = {str(i): ("Enterprise Applications Administrator", f"https://careers.umich.edu/job_detail/{i}/role") for i in range(1, 5)}
        def page(job_id, end, extra=""):
            return Mock(text=f'<main><h1>Enterprise Applications Administrator</h1>SQL. {extra} Posting Begin/End Date 1/1/2020 - {end} <a href="/job_detail/apply/{job_id}">Apply Now</a></main>', status_code=200)
        session = Mock()
        session.get.side_effect = [page(1,"1/1/2099"), page(2,"1/1/2021"), page(99,"1/1/2099"), page(4,"1/1/2099","We cannot sponsor visas.")]
        metrics = {}
        with patch("collect_jobs.michigan_entries", return_value=entries):
            jobs = scan_michigan(session, {"name":"Board","policy":"","policy_note":""}, metrics)
        self.assertEqual(len(jobs),1)
        self.assertEqual(jobs[0]["cap_basis"],"Petitioning entity unverified")
        self.assertEqual(metrics["closed"],2)
        self.assertEqual(metrics["refusals"],1)

class MSUCoverageTest(unittest.TestCase):
    def test_partial_or_blocked_search_is_not_a_zero_match_scan(self):
        from unittest.mock import Mock
        from collect_jobs import scan_msu
        source = {"public_base": "https://careers.msu.edu/jobs/search"}
        for html in ["", '<li data-value="area of interest: information technology" data-count="15"></li>']:
            with self.subTest(html=html):
                session = Mock()
                session.get.return_value.text = html
                with self.assertRaises(ValueError):
                    scan_msu(session, source, {})

class BulkDiscoveryTest(unittest.TestCase):
    def test_sitemap_deduplicates_before_fetching_descriptions(self):
        from collect_jobs import workday_paths
        xml = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join(
            f'<url><loc>https://jobs.example/job/{path}</loc></url>' for path in
            ['Seattle/Systems-Analyst---GHX_REQ-123', 'Systems-Analyst---GHX_REQ-123', 'Nurse_REQ-4']) + '</urlset>'
        candidates, total = workday_paths(xml)
        self.assertEqual(total, 3)
        self.assertEqual(list(candidates), ['Systems-Analyst---GHX_REQ-123'])

    def test_rate_limit_retains_seed_only_for_review_but_404_removes_it(self):
        from unittest.mock import Mock
        from requests import Response
        from collect_jobs import scan_workday
        path = "/job/Systems-Analyst_123"
        source = {"name":"Example University", "site":"Careers", "host":"example.org",
                  "tenant":"example", "public_base":"https://example.org/Careers",
                  "known_paths":{path:"Systems Analyst"}}
        for status in (429, 404):
            with self.subTest(status=status):
                session = Mock()
                response = Response()
                response.status_code = status
                response.url = source["public_base"]
                session.get.return_value = response
                metrics = {}
                self.assertEqual(scan_workday(session, source, metrics), [])
                self.assertEqual(bool(metrics.get("review")), status == 429)
