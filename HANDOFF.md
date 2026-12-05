# US Cap-Exempt H-1B Job Finder — Project handoff

**Status snapshot: December 5, 2026.** Recheck repository state, workflow logs, sources and immigration rules before drawing current conclusions. This is the public-safe version of the project handoff; private applicant details are intentionally omitted.

## 1. Instructions for the receiving developer or assistant

Continue the existing project rather than starting over. Read this document, inspect the current repository and recent workflow logs, then implement the highest-value improvements. Commit and test changes when write access is available. Do not claim a commit, deployment, test result or successful live scan without verification.

The application must remain free, fast, simple, accurate and entirely cloud-based. The end goal is genuine employment opportunities, not a complex scraping framework. Use GitHub Actions for automation and GitHub Pages for the interface. Do not create a ChatGPT scheduled task, require local execution, use paid APIs/proxies, bypass CAPTCHAs or access restrictions, automatically apply to jobs, or publish private candidate details or credentials. Generic search keywords are fine. If write access is unavailable, state that explicitly.

## 2. Project objectives and immigration scope

Find current US technical vacancies potentially eligible for new cap-exempt H-1B sponsorship for international candidates applying from overseas. Focus on universities, qualifying university-affiliated nonprofit entities, nonprofit research organizations and governmental research organizations. Ordinary nonprofits and NGOs are not automatically exempt; academic medical centers, hospitals and their separate legal entities require particular care. Other immigration routes and countries are outside this project's scope.

Cap exemption, a specialty occupation, the applicant's qualifications, institutional staff policy, current restrictions and willingness to sponsor the specific vacancy are distinct requirements. A historical LCA does not prove a visa approval, current vacancy or willingness to hire internationally. Cap-exempt H-1B avoids the annual cap selection cycle when applicable but does not guarantee approval or a later transfer to a cap-subject private employer. There is no definitive UK-style register of licensed cap-exempt sponsors.

Prioritize speed and precision over design. Find recent active vacancies and cross-reference evidence rather than producing huge lists of stale jobs or vague sponsors.

## 3. Generic search profile

Target degree-level enterprise application/SaaS technical support and systems analysis roles, ideally requiring 1–4 years of experience. Prioritize Veeva Vault, Development Cloud, SiteVault, clinical research software, regulated enterprise applications, APIs, integrations, SQL/MySQL, Linux/SSH, HTTP/Postman, logs, XML/JSON, file transfer, SSO/SAML/OAuth/LDAP/TLS, incident management, troubleshooting and root-cause analysis. Secondary keywords include research informatics, IAM, systems administration, AWS, Python, Bash, JavaScript, monitoring and foundational cloud/DevOps. These are search criteria, not assertions about any individual.

Highest priority titles: Application Systems Analyst, Enterprise Application Analyst, Application Analyst, Application Support Engineer/Specialist, Product Support Engineer, Technical Application Specialist, Research Systems Analyst, Clinical Research Systems Analyst, Veeva Vault Systems Analyst, technical Business Systems Analyst, Integration Analyst/Engineer, Developer Support Engineer, Technical Support Engineer (degree-level), Systems Analyst, research informatics and application administration.

Secondary: IAM Analyst, Research Computing Specialist, Systems Administrator and adjacent technical operations roles. Include singular/plural variants, Analyst I/II, Associate, intermediate, Specialist and Engineer. Treat five years and senior titles as review cases if actual requirements are close; do not make title alone decisive. Exclude clearly unsuitable clinical, faculty, student, internship, general helpdesk, senior leadership, citizenship-restricted and clearance-required roles. Hard-exclude explicit refusal of current/future sponsorship or mandatory unrestricted US work authorization. Distinguish required from preferred qualifications and do not confuse EEO boilerplate or authorization-at-start language with definitive refusal. Nationwide US scope.

## 4. Repository, hosting and access

- Repository: https://github.com/hhaitam95/us-cap-exempt-job-finder
- Default branch: main; public.
- Website: https://hhaitam95.github.io/us-cap-exempt-job-finder/
- Actions: https://github.com/hhaitam95/us-cap-exempt-job-finder/actions
- Pages settings: https://github.com/hhaitam95/us-cap-exempt-job-finder/settings/pages
- GitHub Pages source is GitHub Actions; deployment succeeded. Previous connector had push/read but not admin access. Verify current access.
- Last known implementation commit at handoff: b1884506cfe82408983b14f3bc872d3c7ff3d828 (Diversify job sources and add separately labelled historical aggregate fallback).
- GitHub Actions is the sole scheduled mechanism.

## 5. Existing architecture

Python + requests + BeautifulSoup + openpyxl; standard-library CSV/JSON; static Bootstrap 5 interface with vanilla JavaScript; GitHub Actions executes collection and publishes artifacts to GitHub Pages. No server, database service, paid API, local setup or LLM requirement.

| File | Purpose |
|---|---|
| discover_employers.py | Discovers official DOL LCA XLSX URLs, downloads/streams worksheets, filters certified H-1B records by role and IT SOC, deduplicates case numbers, groups employer by normalized name + state, labels institution hints unverified. |
| discover_aggregate.py | Third-party aggregate discovery fallback, separate from official technical H-1B counts. |
| collect_jobs.py | Workday, Michigan RSS and Greenhouse adapters; title and skill filters, refusal detection, source coverage. |
| sources.json | Six institutions, five automated and one manual watchlist; careers URLs and sponsorship evidence. |
| publish_site.py | Builds site/data/dashboard.json from historical and live artifacts, includes watchlist, copies CSV when official data exists. |
| site/index.html, site/app.js | Bootstrap dashboard, jobs and employer tabs, filters, pagination, links, source failure status, counts, watchlist. |
| requirements.txt | requests, beautifulsoup4, openpyxl. |
| tests/test_discovery.py, tests/test_jobs.py, tests/test_aggregate.py | Last run passed eight tests. Expand fixture/schema/freshness/refusal coverage. |
| .github/workflows/discover-employers.yml | Historical import, fallback on official failure; manual or relevant push; employer-discovery artifact. |
| .github/workflows/discover-jobs.yml | Collector, tests, daily cron 17 15 * * * UTC, manual and relevant push; live-vacancies artifact. |
| .github/workflows/publish-pages.yml | Deploys on push, manual dispatch or completed discovery workflows; consumes latest unexpired artifacts. |
| README.md | Project documentation; reconcile outdated early-stage sections. |

Official historical outputs: output/technical_lcas.csv, output/all_technical_employers.csv, output/institution_candidates.csv, output/summary.json. Fallback: output/aggregate_candidates.json. Vacancy output: vacancy-output/jobs.json with checked_at, sources (status/errors) and jobs. Publisher generates static dashboard JSON and deploys site/. Artifacts expire after 30 days; persist successful historical data and live history rather than losing it on expiry or outages. Inspect actual code before changing this architecture.

## 6. Verified execution results at handoff

| Item | Last verified result |
|---|---|
| Website deployment | Success: https://github.com/hhaitam95/us-cap-exempt-job-finder/actions/runs/47510033318 |
| Historical import | Fallback succeeded: https://github.com/hhaitam95/us-cap-exempt-job-finder/actions/runs/47509999420 |
| Aggregate candidates | 3,286; not verified cap-exempt sponsors or necessarily technical employers |
| Official DOL index and direct XLSX | HTTP 403, unresolved |
| Live collector | Workflow succeeded, only 2 of 5 automated sources succeeded: https://github.com/hhaitam95/us-cap-exempt-job-finder/actions/runs/47509999470 |
| Live matches | 0 in successful scans; no nationwide coverage and no confirmed sponsored vacancies |
| Penn, UW, ASU Workday | HTTP 429 on first request |
| Michigan RSS | Request/parser succeeded, zero matches; entry counts and filtering outcomes not logged, coverage unproven |
| Ai2 Greenhouse | Request/parser succeeded, zero matches; board contents not independently established |
| Unit tests | 8/8 passed |
| Daily schedule | Configured; push-triggered run succeeded; actual scheduled execution not yet verified |

A previous concurrent Pages deployment failed or was cancelled; subsequent deployments succeeded. Investigate if recurring, without guessing the cause. The success metric is actionable opportunities, not green workflows.

## 7. Data sources and evidence

### Historical discovery

Official DOL OFLC data: https://www.dol.gov/agencies/eta/foreign-labor/performance . Existing direct FY2026 Q4 fallback: https://www.dol.gov/media/LCA_Disclosure_Data_FY2026_Q4.xlsx (HTTP 403 on GitHub runners; reverify official URL). The importer aims for latest cumulative quarter per fiscal year. SOC filters: 15-1211, 15-1231, 15-1232, 15-1244, 15-1241, 15-1252, 15-1253, 15-1299, 15-1212, 15-1242 and 15-1243. LCA certification is not a petition approval, job opening or cap-exemption determination.

Fallback: https://huggingface.co/datasets/locaihost/us-h1b-perm-employer-sponsors (current code uses /resolve/main/employers.csv.gz). Described as 150,001 employers, October 2023–June 2026, DOL-derived aggregates. Combines certified LCA counts across H-1B/H-1B1/E-3 and all occupations, with only a top job title, possible alias merging and other limitations. Filters institution name hints and presence of H-1B among visa classes. Never label the 3,286 candidates confirmed cap-exempt or their counts technical H-1B filings. Verify documentation, version and reuse terms before expanding reliance. USCIS H-1B Employer Data Hub: https://www.uscis.gov/tools/reports-and-studies/h-1b-employer-data-hub . Consider publicly licensed row-level historical mirrors with verifiable provenance or permitted official feeds. Do not circumvent access denials. Optional browser-only upload of official workbook as a release attachment, if approved; do not require local execution.

### Configured institutions

| Institution | Source | Policy / limitation |
|---|---|---|
| University of Pennsylvania | Workday upenn.wd1.myworkdayjobs.com, tenant upenn, site careers-at-penn | https://global.upenn.edu/isss/h1b-2/ — certain staff; review non-research restrictions |
| University of Washington | Workday uw.wd5.myworkdayjobs.com, tenant uw, site UWHires | https://hr.uw.edu/policies/staff-visa-sponsorship/ — qualifying specialized staff |
| Arizona State University | Workday asu.wd1.myworkdayjobs.com, tenant asu, site ASUStaffCareers | https://issc.asu.edu/faculty-scholars/h-1b-temporary-specialty-occupation — confirm staff and position eligibility |
| University of Michigan | https://careers.umich.edu/search/feed/advanced?career_interest=210&position=F&regular_temporary=R | https://internationalcenter.umich.edu/fsis/nonimmigrant-statuses-processes — official cap-exemption statement in sources.json; verify feed scope |
| Allen Institute for Artificial Intelligence | Greenhouse thealleninstitute | https://allenai.org/careers — international applicants welcomed; exact cap exemption and visa route unverified; distinguish from other Allen entities |
| Michigan State University | Manual https://careers.msu.edu/jobs/search | https://oiss.isp.msu.edu/hosting-and-hiring-units/h-1b-employees — staff eligibility needs review |

### Promising research targets (not verified current vacancies)

- Penn Medicine: Veeva-based research systems, including PennVault CDMS and SiteVault. https://www.med.upenn.edu/pmacs/research-systems and https://www.med.upenn.edu/clinicalresearch/research-technology/ . University and health system hiring entities must not be conflated.
- Virginia Commonwealth University: Veeva SiteVault https://research.vcu.edu/integrity-and-compliance/regulatory-affairs/veeva/
- Boston Children's Hospital: https://research.childrenshospital.org/resources/clinical-research-resources/systems and https://research.childrenshospital.org/resources/research-informatics
- University of Florida Jacksonville: 2020 Veeva partnership https://academicmatters.med.jax.ufl.edu/2020/10/08/research-affairs-fall-2020/ — recheck current use and restrictions.
- Lurie Children's Hospital Chicago: https://research.luriechildrens.org/en/quantitative-science/digital-research-toolkit/research-tools/
- Other candidates: UC Davis, Georgetown, Brandeis, West Virginia University, academic medical centers, affiliated research institutes and independent nonprofit research organizations. Texas Tech has published a staff IT sponsorship policy, but state restrictions need checking. Harvard and Penn State have restrictive staff policies; do not rank simply by general sponsorship volume.
- Prior unconfirmed job leads for regression testing (not verified current openings): Penn Center for Innovation Business Systems Analyst JR00130713, WVU Cancer Institute Research Systems Analyst 30471, UW Medicine Systems Analyst–GHX REQ-0000138395-1, ASU Financial Aid Systems Analyst. Prior research also found explicit no-sponsorship listings.

### Recruitment sources to investigate

Public Greenhouse Job Board API, public Lever postings API, institutional RSS/official feeds, PageUp, iCIMS, SmartRecruiters and other permitted official interfaces. Discovery boards: https://www.higheredjobs.com/ , https://www.hercjobs.org/ , https://www.educause.edu/careers/educause-career-center , https://careers.insidehighered.com/jobs/ . Check terms, robots guidance, documented interfaces, pagination, employer identity and data licensing. Official listings are preferred for verification. Avoid paid subscriptions, unlicensed mass scraping and repeated requests to blocked hosts.

## 8. Remaining implementation plan

### A. Employer and vacancy evidence (next priority)

1. Inspect latest code, logs, artifacts and dashboard JSON. Verify counts match. Confirm that real entries/postings were retrieved rather than a valid but empty or incorrectly filtered endpoint.
2. Add per-source metrics: fetched entries, unique IDs, title matches, descriptions checked, closed jobs, explicit refusals, experience/qualification exclusions, missing fields, final matches, last successful check, status/errors. Distinguish successful empty results from incomplete/failed scans. Log concise details and show coverage in UI.
3. Build a curated JSON employer registry per exact legal entity: stable ID, aliases, official careers URL, adapter type, location, cap-exemption basis, official dated evidence, staff sponsorship policy URL/restrictions, dated technical sponsorship evidence, Veeva/research systems evidence, and status (verified basis/plausible/unknown/restricted). Keep aggregate hints separate. Use manual source-backed entries first, avoid fuzzy name merges without evidence. Start with 20–30 strong institutions; aim for 50–100 as verification and adapters permit, without delaying useful vacancies.
4. Verify current official state/federal restrictions, including overseas initial H-1B petitions where applicable. Prior research raised Texas/Florida public university restrictions and H-1B payment litigation; do not hardcode old dates/amounts as current law. Record source, as-of date, scope, exceptions and review date. Keep employer, state and vacancy restrictions separate.
5. Improve negative sponsorship rules/tests. Generic visa sponsorship does not confirm cap-exempt H-1B. Policies may be limited to research, particular staff classifications, full-time jobs or department approvals.

### B. Real live vacancies and source scale

1. Add reusable Lever and other permitted feed/API adapters, expand verified Greenhouse boards and university feeds. Use actual endpoints confirmed from careers pages/documentation, not guessed board tokens or tenant names. Prioritize technical sponsorship evidence and research application usage. Use efficient bounded requests, pagination, timeouts, caching, respect Retry-After/rate limits. Keep Workday as visibly unavailable/manual if blocked, or retry only as allowed; no access-control bypasses.
2. Prefer permitted sources covering many institutions over a custom scraper for every employer. If a board provides candidate leads only, fetch official details before classifying a job as live; flag blocked/incomplete verification.
3. Improve title synonyms and levels; match descriptions against skills and duties. Extract required vs preferred experience, degree, location, salary and closing date where available. Do not invent missing fields. Use deterministic transparent scoring, not paid LLM calls; score is not visa probability.
4. Validate active status using official structured data and actual application availability where possible; HTTP 200 alone is insufficient. Reject expired deadlines and explicit closed/filled markers. Deduplicate. Preserve posted date, first seen, last verified and last updated separately. Greenhouse updated_at is not posting date. Preserve Workday relative dates as observed or normalize only when reliable. Flag unknown dates; prioritize last 24–72 hours and newly discovered active jobs; older active matches separate.
5. Test fixtures and known positives/negatives. Inspect real records and direct links. Empty scans without exceptions are not proof of reliable collection.

### C. Sponsorship and fit classification

Separate evidence fields:
- cap_exempt_basis: verified institution / plausible / unknown / restricted, exact legal entity and dated source.
- staff_sponsorship_policy: allows relevant staff / conditional / restrictive / unknown, link and scope.
- historical_technical_sponsorship: verified relevant filings or petition evidence / aggregate-only / none found / unknown. No historical evidence does not establish refusal.
- vacancy_sponsorship: explicit H-1B offer / general visa sponsorship (H-1B route unconfirmed) / not stated / explicit refusal / incompatible requirement, short evidence and dated source where practical.
- fit: duties, skills, required experience/education, gaps, transparent ranking.
- vacancy_status: verified active / uncertain / closed / stale.

User-facing labels: Confirmed only with official vacancy-level evidence of qualifying cap-exempt H-1B sponsorship; Promising with verified cap-exempt basis and relevant staff/technical sponsorship evidence but no vacancy confirmation; Unconfirmed for plausible insufficient evidence; Excluded for explicit disqualifiers. Consider separate “Explicit visa sponsorship — H-1B route unconfirmed” label. Explicit refusal overrides general policy. Allow separate filtering of uncertain leads. No label guarantees approval or an offer.

### D. Practical website features

Keep Bootstrap and simple JSON. Default to actionable recently verified live opportunities, not 3,286 aggregate candidates. Show role, exact employer, city/state, salary if published, posted/first seen/last checked dates, skill hits and major gaps, sponsorship status/evidence, direct application link. Add search/filters (new since last scan, sponsorship, fit, location, role, employer) and newest/strongest-fit sorting. Clear counts for confirmed, promising, unconfirmed, checked, excluded, successes/failures. Report “no results within checked sources,” not “no US jobs.” Keep employer watchlist secondary. Optional local browser-only applied/saved state; never publish application history. No authentication/backend initially. Safe DOM text and HTTPS URLs for untrusted source data.

### E. Reliable daily production automation

- GitHub Actions only. Existing 15:17 UTC daily scan acceptable; retain manual dispatch. Historical refresh less often (monthly/quarterly) if permitted source available.
- Persist minimal public job snapshots and stable IDs (e.g. data branch or committed sanitized JSON, explicit workflow permissions and safe concurrency) to track first-seen, removal/closure and changes beyond artifact expiry. Retain stale-marked prior data on source failures, not false closure; retain last valid historical snapshot. Never overwrite all valid data with all-failed scan. No huge raw datasets or private data in Git.
- Deploy consistent snapshots; handle races between historical/vacancy workflows, retries, cancellations and failed-artifact selection. Separate live jobs from historical import status. Show last attempt, last success, time zone and source coverage. Warn on stale scans.
- Test source parsing, empty vs failure, dates, duplicates, refusal/ambiguity, title/experience matching, safe links, snapshot merge and publication. Check syntax/integration workflows. Verify manual/push scan and at least one scheduled run, with live records and successful Pages publication. Keep logs clear, dependencies minimal, and usage within free service limits.
- Optional once core works: RSS/Atom of newly discovered jobs or GitHub Actions summary with links. No ChatGPT schedule or paid notification services.

## 9. Definition of done and priorities

The application is usable when the browser shows current, relevant jobs from a meaningful set of potential cap-exempt employers without installing or running anything locally. Daily collection and automatic deployment must work; the website must report real sponsorship uncertainty, source failures, dates and coverage. Highest practical coverage, not an unverifiable claim that every US vacancy was scraped. Prioritize genuine live jobs over completing a perfect historical database.

Next implementation order:
1. Inspect latest repo, runs and dashboard JSON. Add per-source metrics and freshness/refusal checks.
2. Add curated employer registry with dated cap-exemption/staff-policy evidence and several verified non-Workday sources. Implement reusable Lever or other documented adapter where viable. Obtain actual vacancies, manually verify a sample.
3. Add persistence, deduplication, first-seen tracking and sponsorship evidence labels. Expand coverage in batches toward 50–100 qualified employers (target, not promise).
4. Simplify website around new relevant opportunities and verify daily Actions + Pages end-to-end. Refine actual results, not unnecessary infrastructure.

Do not wait for perfect classification of all 3,286 candidates before collecting vacancies. Do not claim nationwide coverage or confirmed sponsorship without evidence. If scans fail or return zero matches, report the reason and improve permitted coverage.

## 10. Suggested prompt for a new conversation

> Read HANDOFF.md in https://github.com/hhaitam95/us-cap-exempt-job-finder and continue the existing project. Find genuine, still-open US technical jobs in enterprise application support and systems analysis that could sponsor a new cap-exempt H-1B for candidates overseas. Keep the website free and browser-based with GitHub Pages and GitHub Actions; no local commands, paid APIs, proxies or ChatGPT scheduled tasks. Inspect the latest repo and workflow logs first, then implement the highest-value next improvements, including employer evidence verification, live-source coverage, vacancy accuracy and persistence. Commit and test when access permits. Keep the UI simple and avoid overengineering. Report what changed, what was tested, how many genuine job opportunities were found and what remains blocked. Never confuse historical filings or nonprofit status with confirmed cap-exempt sponsorship.


## Update: jobs-first bulk discovery (December 5, 2026)

The user prioritizes rapid nationwide discovery over perfect employer-by-employer verification. The existing hourly workflow (minute 17 UTC) is retained. Added experimental YubHub nationwide public search (https://yubhub.co/api/; CC BY 4.0, required attribution, 30 search requests/minute), Himalayas US remote search (https://himalayas.app/docs/remote-jobs-api; attribution; shared public quota), CSU systemwide IT directory and KU official staff list. Historical snapshot is downloaded opportunistically into historical-context to match exact normalized employer names, not as proof of sponsorship. Results from bulk indexes and incomplete official checks go into a distinct searchable review queue; no automatic applications. Known ASU Indeed link retained as alternate for blocked requisition. Broad queries and bounded pagination are intentionally not exhaustive. Inspect actual workflow logs, API response schemas, coverage metrics and resulting links; do not claim new sources work before testing. No new paid service or local execution.


## December 5 specialization update
Generic technical search criteria prioritize Vault Platform, RIM (Registrations, Submissions, Archive, Publishing) and Safety over regulatory/PV systems, other Vault applications (SiteVault, Clinical, CDMS, Quality), adjacent research technology and general IT. Clinical/CDMS are transferable platform matches, not direct domain experience. Search title and available descriptions, include technical regulatory/PV analysts with unusual titles, exclude medical case processing and explicit sponsorship refusals. Domain ranking is independent of immigration evidence. Hourly schedule unchanged. New research leads in research_leads.json are dated, review-only and expire after two weeks unless re-researched. No private applicant information. Exact product matches at cap-exempt institutions remain scarce; do not imply that a Veeva mention establishes eligibility.
