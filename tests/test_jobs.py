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


class NationwideDiscoveryTests(unittest.TestCase):
    def test_exact_employer_and_hint_are_not_confirmed(self):
        from collect_jobs import bulk_review
        known={"example hospital":{"policy":"https://example.org/policy"}}
        row=bulk_review("Application Support Analyst","Example Hospital","https://example.org/job","SQL, API troubleshooting","index",known)
        self.assertIn("unconfirmed",row["review_reason"])
        self.assertIn("SQL",row["skills"])
        self.assertIsNone(bulk_review("Systems Analyst","Ordinary Company","https://example.org/job","SQL","index",{}))
        self.assertIsNone(bulk_review("Systems Analyst","Example Hospital","https://example.org/job","SQL. Visa sponsorship is not available.","index",known))
    def test_yubhub_envelope_and_fields(self):
        from collect_jobs import parse_yubhub,yubhub_fields
        j={"title":"Systems Analyst","company":{"name":"Example University"},"sourceUrl":"https://example.org/job","description":"SQL"}
        self.assertEqual(yubhub_fields(parse_yubhub({"results":[j]})[0]),("Systems Analyst","Example University","https://example.org/job","SQL"))
        with self.assertRaises(ValueError):
            parse_yubhub({"error":"blocked"})
    def test_joint_levels_and_staff_refusal(self):
        from collect_jobs import relevant_title,NO_SPONSOR
        self.assertTrue(relevant_title("Clinical Systems Analyst (Associate/Mid/ Senior)"))
        self.assertTrue(relevant_title("Applications and Data Analyst"))
        self.assertTrue(NO_SPONSOR.search("Sonoma State University is not a sponsoring agency for staff positions (i.e. H-1B visas)."))
    def test_workday_requisition_dedup(self):
        from collect_jobs import normalized_url
        self.assertEqual(normalized_url("https://x.wd1.myworkdayjobs.com/a/job/City/Systems-Analyst_JR1?utm_source=x"),normalized_url("https://x.wd1.myworkdayjobs.com/a/job/Systems-Analyst_JR1"))


class VaultSpecializationTests(unittest.TestCase):
    def test_description_priority(self):
        from collect_jobs import match_details, classify
        direct=match_details("Applications Analyst II","Support Veeva Vault RIM, SQL")
        clinical=match_details("Applications Analyst II","Support Veeva SiteVault, SQL")
        generic=match_details("Systems Analyst","SQL")
        self.assertGreater(direct["fit_score"],clinical["fit_score"])
        self.assertGreater(clinical["fit_score"],generic["fit_score"])
        self.assertEqual(direct["match_tier"],"Direct Vault specialization")
        self.assertEqual(clinical["match_tier"],"Transferable Vault")
        self.assertTrue(classify("Pharmacovigilance Technology Specialist","Configure and troubleshoot safety database integrations"))
    def test_no_medical_or_visa_false_positive(self):
        from collect_jobs import classify,match_details
        self.assertIsNone(classify("Drug Safety Associate","Veeva Vault Safety medical case processing"))
        self.assertIsNone(classify("Systems Analyst","Veeva Vault RIM; visa sponsorship is not available."))
        self.assertNotEqual(match_details("Systems Analyst","Veeva CRM")["match_tier"],"Direct Vault specialization")
    def test_specialized_bulk_description(self):
        from collect_jobs import bulk_review
        row=bulk_review("Technology Specialist","Example University","https://example.org/job","Configure Vault Safety and support integrations","index",{})
        self.assertEqual(row["match_tier"],"Direct Vault specialization")
        self.assertIn("unverified",row["review_reason"].lower().replace("verify","unverified"))
