"""Discover historical H-1B technical employers; never infer legal cap exemption."""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from openpyxl import load_workbook

SOURCE = "https://www.dol.gov/agencies/eta/foreign-labor/performance"
INDEXES = (SOURCE, "https://www.dol.gov/node/138147?lang=es")
FILE = re.compile(r"lca_disl?closure_data_fy(\d{4})_q([1-4])(?:[^/]*)\.xlsx$", re.I)
TARGET = re.compile(
    r"\b(?:veeva|sitevault|(?:application|product|developer|technical|systems?|"
    r"software|platform|infrastructure|integration|customer|it|production|clinical)\s+"
    r"(?:technical\s+)?support|(?:business|research|clinical|enterprise|application|"
    r"computer|information|it|clinical research)\s+systems?\s+analyst|"
    r"systems?\s+analyst|integration\s+(?:analyst|engineer|specialist)|"
    r"applications?\s+(?:analyst|engineer|specialist|administrator)|"
    r"technical\s+application\s+specialist|research\s+(?:informatics|computing)|"
    r"identity\s+(?:and\s+access\s+management|management)|iam\s+analyst|"
    r"systems?\s+administrator|informatics\s+analyst)\b", re.I
)
TECH_SOC = {"15-1211", "15-1231", "15-1232", "15-1244", "15-1241", "15-1252",
            "15-1253", "15-1299", "15-1212", "15-1242", "15-1243"}
ORG = re.compile(r"\b(?:university|universities|college|hospital|medical center|"
                 r"health system|research institute|research foundation|"
                 r"research center|research laboratory|research lab|"
                 r"cancer center|nonprofit|non-profit)\b", re.I)
REQUIRED = {"CASE_NUMBER", "CASE_STATUS", "VISA_CLASS", "JOB_TITLE", "SOC_CODE",
            "EMPLOYER_NAME", "EMPLOYER_STATE", "NAICS_CODE", "DECISION_DATE"}

def clean(value):
    return str(value).strip() if value is not None else ""

def norm(value):
    return " ".join(clean(value).upper().split())

def eligible(row):
    return (norm(row["VISA_CLASS"]) == "H-1B"
            and norm(row["CASE_STATUS"]) == "CERTIFIED"
            and bool(TARGET.search(clean(row["JOB_TITLE"])))
            and clean(row["SOC_CODE"])[:7] in TECH_SOC)

def hint(row):
    code = clean(row["NAICS_CODE"])
    if code.startswith("6113"):
        return "higher_education_naics"
    if code.startswith("622"):
        return "hospital_naics"
    if code.startswith("5417"):
        return "research_naics"
    if ORG.search(clean(row["EMPLOYER_NAME"])):
        return "institution_name_hint"
    return "unclassified"

def discover(session, years):
    found = {}
    for page in INDEXES:
        try:
            response = session.get(page, timeout=(15, 60))
            response.raise_for_status()
            for a in BeautifulSoup(response.text, "html.parser").select("a[href]"):
                url = urljoin(response.url, a["href"])
                host = urlsplit(url).hostname
                if host not in {"www.dol.gov", "dol.gov"}:
                    continue
                m = FILE.search(urlsplit(url).path.rsplit("/", 1)[-1])
                if m:
                    year, quarter = map(int, m.groups())
                    found.setdefault((year, quarter), url)
        except requests.RequestException as exc:
            print(f"Index unavailable: {page}: {exc}")
    if not found:
        # Direct URL published on the official OFLC index; no proxy or access bypass.
        if years != 1:
            raise RuntimeError("Index unavailable; direct fallback covers FY2026 only. Use --years 1.")
        return ["https://www.dol.gov/media/LCA_Disclosure_Data_FY2026_Q4.xlsx"]
    selected = []
    for year in sorted({y for y, q in found}, reverse=True)[:years]:
        # Use the latest cumulative disclosure for each fiscal year.
        q = max(q for y, q in found if y == year)
        selected.append(found[year, q])
    return selected

def download(session, url, cache):
    path = cache / urlsplit(url).path.rsplit("/", 1)[-1]
    cache.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return path
    tmp = path.with_suffix(".part")
    try:
        with session.get(url, stream=True, timeout=(20, 120)) as response:
            response.raise_for_status()
            with tmp.open("wb") as stream:
                for chunk in response.iter_content(1024 * 1024):
                    stream.write(chunk)
        with tmp.open("rb") as stream:
            if stream.read(4) != b"PK\x03\x04":
                raise ValueError(f"Not an XLSX archive: {url}")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return path

def rows(path):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in book.worksheets:
            iterator = sheet.iter_rows(values_only=True)
            headers = [norm(x) for x in next(iterator, ())]
            if not REQUIRED.issubset(headers):
                continue
            positions = {key: headers.index(key) for key in REQUIRED}
            for values in iterator:
                yield {k: values[i] if i < len(values) else None
                       for k, i in positions.items()}
            return
        raise ValueError(f"Missing expected LCA fields in {path}")
    finally:
        book.close()

def build(sources, output):
    output.mkdir(parents=True, exist_ok=True)
    groups = {}
    seen = set()
    counts = Counter()
    fields = ["case_number", "employer_name", "employer_state", "job_title",
              "soc_code", "decision_date", "naics_code", "institution_hint",
              "cap_exempt_status", "source"]
    with (output / "technical_lcas.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for path, source in sources:
            for row in rows(path):
                counts["rows_read"] += 1
                if not eligible(row):
                    continue
                case = clean(row["CASE_NUMBER"])
                employer = clean(row["EMPLOYER_NAME"])
                state = norm(row["EMPLOYER_STATE"])
                if not case or not employer or case in seen:
                    continue
                seen.add(case)
                title = clean(row["JOB_TITLE"])
                date = clean(row["DECISION_DATE"])[:10]
                category = hint(row)
                key = (norm(employer), state)
                g = groups.setdefault(key, {
                    "employer_name": employer, "employer_state": state,
                    "certified_lca_count": 0, "latest_decision_date": "",
                    "titles": Counter(), "hints": set(), "sources": set()
                })
                g["certified_lca_count"] += 1
                g["latest_decision_date"] = max(g["latest_decision_date"], date)
                g["titles"][title] += 1
                g["hints"].add(category)
                g["sources"].add(source)
                writer.writerow(dict(case_number=case, employer_name=employer,
                    employer_state=state, job_title=title, soc_code=clean(row["SOC_CODE"]),
                    decision_date=date, naics_code=clean(row["NAICS_CODE"]),
                    institution_hint=category, cap_exempt_status="unverified",
                    source=source))
    ranked = []
    for g in groups.values():
        hints = g.pop("hints") - {"unclassified"}
        titles = g.pop("titles")
        urls = g.pop("sources")
        ranked.append({**g, "institution_hints": "; ".join(sorted(hints)) or "unclassified",
                       "example_titles": "; ".join(t for t, _ in titles.most_common(8)),
                       "cap_exempt_status": "unverified",
                       "staff_sponsorship_policy": "unverified",
                       "sources": "; ".join(sorted(urls))})
    ranked.sort(key=lambda g: (-g["certified_lca_count"], g["employer_name"]))
    columns = ["employer_name", "employer_state", "certified_lca_count",
               "latest_decision_date", "institution_hints", "example_titles",
               "cap_exempt_status", "staff_sponsorship_policy", "sources"]
    candidates = [g for g in ranked if g["institution_hints"] != "unclassified"]
    for filename, records in (("all_technical_employers.csv", ranked),
                              ("institution_candidates.csv", candidates)):
        with (output / filename).open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(records)
    summary = {**counts, "matching_certified_lcas": len(seen),
               "technical_employers": len(ranked),
               "institution_candidates": len(candidates),
               "sources": [source for _, source in sources],
               "warning": "Historical LCAs and institution hints do not verify cap exemption or current sponsorship."}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    if not counts["rows_read"] or not seen:
        raise RuntimeError("No matching records; inspect source schema and filters.")
    return summary

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--years", type=int, default=2)
    parser.add_argument("--input", type=Path, nargs="+", help="Local official LCA XLSX files")
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()
    if args.years < 1:
        parser.error("--years must be positive")
    with requests.Session() as session:
        session.headers["User-Agent"] = "CapExemptJobFinder/0.1 (public OFLC disclosure research)"
        if args.input:
            sources = [(p, p.name) for p in args.input]
        else:
            sources = [(download(session, u, Path(".cache")), u)
                       for u in discover(session, args.years)]
        build(sources, args.output)

if __name__ == "__main__":
    main()
