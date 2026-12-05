# US Cap-Exempt Job Finder

Free, evidence-first discovery of US technical vacancies at potential H-1B cap-exempt institutions.

## Stage 1: historical employer discovery

Use US Department of Labor (OFLC) LCA disclosure files to identify employers with certified H-1B labor condition applications for relevant technical occupations. An LCA is not a visa approval, a current vacancy, proof of cap exemption, or evidence that an employer will sponsor an overseas applicant. Employer classification is a discovery hint only.

Source: https://www.dol.gov/agencies/eta/foreign-labor/performance

### Developer-only local testing (not required to use the website)

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    python -m unittest discover -s tests
    python discover_employers.py --years 2

The importer discovers official download links for the latest available cumulative quarter per fiscal year. If the official website blocks automated requests, download the main LCA disclosure XLSX files manually and run:

    python discover_employers.py --input /path/to/disclosure.xlsx

Outputs in output/:

- technical_lcas.csv: matching certified historical filings (deduplicated by case number).
- all_technical_employers.csv: employers grouped by reported name and state.
- institution_candidates.csv: institution-name or industry-code discovery hints, not verified cap-exempt employers.
- summary.json: counts and source provenance.

Filters combine relevant technical job titles and IT occupational codes. They are intentionally conservative and will miss some unusual titles; the candidate list is not exhaustive. Employer names may have aliases, and the same legal entity can appear in multiple states. No applicant personal information is required.

## Next stages

1. Independently verify legal cap exemption and staff sponsorship policies for candidates.
2. Collect current vacancies from permitted official career sources.
3. Filter by relevant experience, immigration restrictions, and freshness.
4. Schedule hourly vacancy discovery using GitHub Actions.

No paid APIs or personal applicant information are required.

## Web dashboard (GitHub Pages)

Enable **Settings → Pages → Build and deployment → Source → GitHub Actions** once as repository administrator. Then run **Actions → Publish dashboard → Run workflow** if the initial push did not deploy. The expected site URL is https://hhaitam95.github.io/us-cap-exempt-job-finder/.

The dashboard is static and needs no server, local install, paid APIs or applicant data. It publishes automatically after a historical import completes, after dashboard changes, or on manual dispatch. The most recent unexpired historical artifact is used; failed imports are visibly labelled. Historical artifacts currently expire after 30 days, so refresh the import before expiration. The live jobs tab intentionally remains unconnected until the vacancy collector is implemented. No candidate is labelled a verified sponsor based solely on LCA data.

If the DOL source rejects GitHub runners, the import fails visibly rather than fabricating records. Resolve source availability before scheduling production imports.

## Live vacancy pilot
The source registry includes universities, medical employers and research institutions. The live collector runs independently of the DOL import at minute 17 of each hour UTC, on changes, or manually. It uses public Workday listing and detail interfaces; a blocked/changed source is reported rather than silently treated as having no jobs. The pilot has limited coverage and no confirmed vacancy sponsorship; each lead needs manual confirmation, including the actual hiring entity and eligibility. No personal data or paid service is required. The official FY2026 workbook URL is used as a single-year fallback if the DOL index is unavailable; if the workbook itself is blocked the import remains failed.

## Source diversification
Michigan official RSS (IT, full-time regular) and Ai2's documented public Greenhouse API are additional pilot adapters. The feed can have limited coverage; a successful scan is not a nationwide result. Michigan State is a manual watchlist entry. Ai2's nonprofit research status is a lead, not a confirmed legal cap exemption. Workday errors remain explicit. If the official DOL import fails, a separate third-party public-domain aggregate dataset (locaihost, https://huggingface.co/datasets/locaihost/us-h1b-perm-employer-sponsors) is used for discovery only. It covers Oct 2023–June 2026, combines H-1B/H-1B1/E-3 for all titles, and may merge employer aliases. Its figures are never counted as matching technical H-1B LCAs. Historical and live job runs are independent.