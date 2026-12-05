"""Small, conservative collector of public Workday vacancies. No login or paid API."""
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urljoin
from zoneinfo import ZoneInfo
from html import unescape
from email.utils import parsedate_to_datetime

import requests
from bs4 import BeautifulSoup
from discover_employers import TARGET

EXCLUDE = re.compile(r"\b(?:director|manager|principal|senior|lead|architect|intern|student|faculty|professor|help\s?desk)\b", re.I)
NO_SPONSOR = re.compile(r"(?:\bno (?:visa |immigration |h-?1b )?sponsorship\b|(?:not|unable to|cannot|will not|does not|do not)\s+(?:be\s+)?(?:provide|offer|consider|support|sponsor|eligible for|available for)\b.{0,80}\b(?:visa|sponsorship|h-?1b)\b|\b(?:visa|immigration|h-?1b)\s+sponsorship\b.{0,60}\b(?:not available|not offered|not provided|not supported|not eligible)\b|\b(?:without|without requiring)\s+(?:visa |immigration |employer )?sponsorship\b|\b(?:must|required to) (?:be|have)\b.{0,60}\b(?:u\.?s\.? citizen|security clearance|unrestricted work authorization)\b)", re.I)
NO_SPONSOR = re.compile(NO_SPONSOR.pattern + r"|\b(?:sponsorship|visa sponsorship) (?:is|will be) unavailable\b|\b(?:does not|cannot|will not|unable to) sponsor (?:an? |employment |work |immigration )?(?:visas?|applicants?|candidates?)\b", re.I)
SKILLS = {"Veeva/Vault":r"\b(?:veeva|sitevault|vault cdms)\b","API/integrations":r"\b(?:apis?|rest|integrations?)\b","SQL":r"\b(?:sql|mysql|database queries)\b","Linux":r"\b(?:linux|ssh|unix)\b","SSO/IAM":r"\b(?:sso|saml|oauth|ldap|identity management)\b","SaaS":r"\b(?:saas|enterprise applications?|application support)\b","Troubleshooting":r"\b(?:troubleshoot\w*|incident management|root cause|technical support)\b","Research systems":r"\b(?:clinical research|research systems|research informatics|ctms|edc)\b"}
QUERIES=("systems analyst","system analyst","application analyst","application support","technical support","integration analyst","research computing","research informatics","identity management","Veeva","systems administrator","application specialist","developer support")
def now():
    return datetime.now(timezone.utc).isoformat()
def relevant_title(title):
    # A joint intermediate/senior opening explicitly accepts the lower level.
    level = re.sub(r"\bintermediate\s*/\s*senior\b", "intermediate", title, flags=re.I)
    return bool(TARGET.search(title) and not EXCLUDE.search(level))

def classify(title, description):
    if re.search(r"\bclassified systems? administrator\b", title, re.I):
        return None
    if not relevant_title(title) or NO_SPONSOR.search(description):
        return None
    skills=[name for name,pattern in SKILLS.items() if re.search(pattern,description,re.I)]
    if not skills:
        return None
    # Do not mistake benefits, EEO boilerplate or general H-1B references for an offer.
    return skills
def json_request(session, method, url, **kwargs):
    response=session.request(method,url,timeout=(10,30),**kwargs)
    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After")
        delay = 5
        if retry_after is not None:
            try:
                delay = int(retry_after)
            except ValueError:
                try:
                    deadline = parsedate_to_datetime(retry_after)
                    delay = (deadline - datetime.now(timezone.utc)).total_seconds()
                except (TypeError, ValueError, OverflowError):
                    response.raise_for_status()
        if delay <= 30:
            time.sleep(max(1, delay))
            response=session.request(method,url,timeout=(10,30),**kwargs)
    response.raise_for_status()
    return response.json()
def workday_paths(xml):
    root = ET.fromstring(xml)
    if root.tag.split("}")[-1] != "urlset":
        raise ValueError("Unexpected vacancy sitemap format")
    paths = {}
    locations = root.findall("{*}url/{*}loc")
    for item in locations:
        path = urlsplit(item.text or "").path
        if "/job/" not in path:
            continue
        path = "/job/" + path.split("/job/", 1)[1]
        slug = path.rsplit("/", 1)[-1]
        title = slug.rsplit("_", 1)[0].replace("-", " ")
        if relevant_title(" ".join(title.split())):
            paths[slug] = path
    return paths, len(locations)

def scan_workday(session, s, metrics):
    candidates = {p.rsplit("/", 1)[-1]: p for p in s.get("known_paths", [])}
    errors = []
    results = []
    review = []
    try:
        index = session.get(f"https://{s['host']}/{s['site']}/siteMap.xml", timeout=(5, 15))
        index.raise_for_status()
        discovered, metrics["sitemap_entries"] = workday_paths(index.content)
        # Keep the location-independent form for known requisitions.
        candidates = {**discovered, **candidates}
    except (requests.RequestException, ValueError, ET.ParseError) as exc:
        errors.append(str(exc))
    metrics.update(candidate_titles=len(candidates), descriptions_checked=0)
    rate_limited = False
    for slug, path in candidates.items():
        label = s.get("known_paths", {}).get(path) or " ".join(slug.rsplit("_", 1)[0].replace("-", " ").split())
        candidate = {"title": label, "employer": s["name"], "url": s["public_base"] + path}
        if rate_limited:
            review.append(candidate)
            continue
        api = f"https://{s['host']}/wday/cxs/{s['tenant']}/{s['site']}"
        try:
            response = session.get(api + path, timeout=(5, 15))
            if response.status_code in (404, 410):
                continue
            response.raise_for_status()
            job = response.json()["jobPostingInfo"]
            metrics["descriptions_checked"] += 1
            if (job.get("canApply") is not True or job.get("posted") is not True
                or job.get("jobPostingId") != slug
                or job.get("country", {}).get("descriptor") not in ("United States of America", "United States")):
                continue
            if job.get("endDate") and job["endDate"][:10] < datetime.now(timezone.utc).date().isoformat():
                continue
            desc = BeautifulSoup(job["jobDescription"], "html.parser").get_text(" ", strip=True)
            row = job_record(s, job["title"], desc, s["public_base"] + path, job.get("location", ""), job.get("postedOn", ""))
            if row:
                row["sponsorship_status"] = "Unconfirmed — vacancy sponsorship requires verification"
                results.append(row)
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            errors.append(str(exc))
            review.append(candidate)
            rate_limited = isinstance(exc, requests.HTTPError) and exc.response.status_code == 429
    if review:
        metrics["review"] = review
    if errors:
        metrics.update(status="partial" if results or metrics.get("sitemap_entries") else "failed",
                       error=errors[0][:250])
    return results

def job_record(s, title, description, url, location="", posted="", updated=""):
    skills=classify(title,description)
    if not skills or urlsplit(url).scheme!="https":
        return None
    return {"title":title,"employer":s["name"],"location":location,"url":url,
            "posted_at":posted,"updated_at":updated,"checked_at":now(),
            "sponsorship_status":"Unconfirmed — employer policy exists",
            "policy_url":s["policy"],"policy_note":s["policy_note"],
            "cap_basis":s.get("cap_basis","Unverified"),"cap_source":s.get("cap_source",""),
            "skills":skills,"fit_score":len(skills)+3*("Veeva/Vault" in skills)}
def scan_greenhouse(session,s):
    data=json_request(session,"GET",f"https://boards-api.greenhouse.io/v1/boards/{s['board']}/jobs",params={"content":"true"})
    postings=data.get("jobs")
    if not isinstance(postings,list):
        raise ValueError("Unexpected Greenhouse schema")
    results=[]
    for j in postings:
        title=j.get("title","")
        if not relevant_title(title):
            continue
        description=BeautifulSoup(unescape(j.get("content") or ""),"html.parser").get_text(" ",strip=True)
        if not description:
            raise ValueError("Missing Greenhouse job description")
        row=job_record(s,title,description,j.get("absolute_url",""),(j.get("location") or {}).get("name",""),updated=j.get("updated_at",""))
        if row:
            results.append(row)
    return results

def michigan_entries(session, source):
    page = source["public_base"]
    entries = {}
    visited = set()
    while page:
        if page in visited or len(visited) >= 10:
            raise ValueError("Incomplete Michigan pagination")
        visited.add(page)
        response = session.get(page, timeout=(10, 30))
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        table = soup.select_one("main table")
        if not table or "Job Opening ID" not in table.get_text(" ", strip=True):
            raise ValueError("Michigan search table unavailable")
        for row in table.select("tbody tr"):
            link = row.select_one('a[href^="/job_detail/"]')
            match = re.fullmatch(r"/job_detail/(\d+)/[^/?#]+", link["href"]) if link else None
            if not match:
                raise ValueError("Unexpected Michigan search row")
            entries[match[1]] = (link.get_text(" ", strip=True), urljoin(page, link["href"]))
        nxt = soup.select_one('.pager__item--next a, a[rel~=next]')
        page = urljoin(page, nxt["href"]) if nxt else ""
        if page and (urlsplit(page).netloc != "careers.umich.edu" or urlsplit(page).path != "/search-jobs"):
            raise ValueError("Unexpected Michigan next page")
    return entries

def scan_michigan(session, s, metrics):
    entries = michigan_entries(session, s)
    results = []
    metrics.update(unique_postings=len(entries), title_matches=0, descriptions_checked=0,
                   closed=0, refusals=0, missing_deadline=0)
    today = datetime.now(ZoneInfo("America/Detroit")).date()
    for job_id, (title, url) in entries.items():
        if not relevant_title(title):
            continue
        metrics["title_matches"] += 1
        detail = session.get(url, timeout=(10, 30))
        if detail.status_code in (404, 410):
            metrics["closed"] += 1
            continue
        detail.raise_for_status()
        main = BeautifulSoup(detail.text, "html.parser").find("main")
        if not main or not main.select_one("h1") or main.h1.get_text(" ", strip=True) != title:
            raise ValueError("Michigan detail does not match listing")
        desc = main.get_text(" ", strip=True)
        metrics["descriptions_checked"] += 1
        dates = re.search(r"Posting Begin/End Date\s*(\d+/\d+/\d{4})\s*[-–]\s*(\d+/\d+/\d{4})", desc)
        if not dates:
            metrics["missing_deadline"] += 1
            continue
        start, end = [datetime.strptime(d, "%m/%d/%Y").date() for d in dates.groups()]
        if not start <= today <= end or not main.select_one(f'a[href="/job_detail/apply/{job_id}"]'):
            metrics["closed"] += 1
            continue
        if NO_SPONSOR.search(desc):
            metrics["refusals"] += 1
            continue
        location = main.select_one(".field_job_work_location")
        row = job_record(s, title, desc, url, location.get_text(strip=True) if location else "", start.isoformat())
        if row:
            department = main.select_one(".field_job_department")
            row.update(closing_date=end.isoformat(), employer=department.get_text(strip=True) if department else "U-M Careers listing",
                       sponsorship_status="Unconfirmed — verify hiring entity and sponsorship",
                       policy_note="U-M staff policy applies only if the university is the petitioning employer.",
                       cap_basis="Petitioning entity unverified", cap_source="")
            results.append(row)
    return results

def scan_msu(session, source, metrics):
    # The university's IT category includes generic staff classifications.
    response = session.get(source["public_base"], timeout=(10, 30))
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    category = soup.select_one('[data-value="area of interest: information technology"]')
    if not category or not category.has_attr("data-count"):
        raise ValueError(f"MSU category results unavailable (HTTP {response.status_code})")
    links = {a["href"]: a.get_text(" ", strip=True)
             for a in soup.select(".job-search-results-card-title a[href]")}
    if len(links) != int(category["data-count"]):
        raise ValueError("Incomplete MSU IT category results")
    metrics.update(unique_postings=len(links), descriptions_checked=0)
    found = []
    for url, title in links.items():
        generic = bool(re.fullmatch(r"Information Technologist (I|II)", title, re.I))
        if not (relevant_title(title) or generic):
            continue
        if urlsplit(url).netloc != "careers.msu.edu" or not url.startswith("https://careers.msu.edu/jobs/"):
            raise ValueError("Unexpected MSU posting URL")
        detail = session.get(url, timeout=(10, 30))
        if detail.status_code in (404, 410):
            continue
        detail.raise_for_status()
        page = BeautifulSoup(detail.text, "html.parser")
        posting = next((item for node in page.select('script[type="application/ld+json"]')
                        for item in [json.loads(node.get_text())]
                        if isinstance(item, dict) and item.get("@type") == "JobPosting"), None)
        if not posting or posting.get("title") != title:
            raise ValueError("MSU job details unavailable or mismatched")
        metrics["descriptions_checked"] += 1
        if posting.get("hiringOrganization", {}).get("name") != source["name"]:
            continue
        if not page.find("a", href=True, string=re.compile(r"^\s*Apply Now\s*$", re.I)):
            continue
        deadline = re.search(r"Closing at:\s*([A-Z][a-z]{2} \d{1,2} \d{4}) - (\d{1,2}:\d{2})", page.get_text(" ", strip=True))
        if not deadline:
            continue
        closes = datetime.strptime(" ".join(deadline.groups()), "%b %d %Y %H:%M").replace(tzinfo=ZoneInfo("America/Detroit"))
        if closes <= datetime.now(timezone.utc):
            continue
        desc = BeautifulSoup(posting["description"], "html.parser").get_text(" ", strip=True)
        if generic and not re.search(r"specializing in identity and access management", desc, re.I):
            continue
        display = title + " (Identity and Access Management)" if generic else title
        locations = posting.get("jobLocation") or []
        address = (locations[0] if isinstance(locations, list) and locations else {}).get("address", {})
        row = job_record(source, display, desc, url, address.get("addressLocality", ""), posting.get("datePosted", "")[:10])
        if row:
            row["closing_date"] = closes.date().isoformat()
            if "export-controlled" in desc.lower():
                row["policy_note"] += ". Posting requires ability to work with export-controlled items."
            found.append(row)
    return found

def scan_uc_directory(session, source, metrics):
    # The systemwide index carries official campus links and abbreviated descriptions.
    # Publish these separately until the individual posting is verified.
    review = {}
    seen = set()
    errors = []
    for query in ("systems analyst", "application support", "application analyst", "research informatics"):
        url = source["public_base"]
        params = {"keywords": query, "search": ""}
        for _ in range(5):
            try:
                response = session.get(url, params=params, timeout=(5, 20))
                response.raise_for_status()
                page = BeautifulSoup(response.text, "html.parser")
                cards = page.select(".jobspot")
                if not cards and not re.search(r"no (jobs|results|matches)", page.get_text(" ", strip=True), re.I):
                    raise ValueError("UC search results unavailable")
                for card in cards:
                    link = card.select_one("a.jtitle[href]")
                    if not link:
                        continue
                    target = link["href"]
                    title = link.get_text(" ", strip=True)
                    if urlsplit(target).scheme != "https" or not relevant_title(title):
                        continue
                    organization = card.select_one(".jloc")
                    summary = card.select_one(".jdesc")
                    if summary and NO_SPONSOR.search(summary.get_text(" ", strip=True)):
                        continue
                    review[target] = {"title": title, "employer": "UC · " + (organization.get_text(strip=True) if organization else "See posting"), "url": target}
                seen.update(a["href"] for a in page.select(".jobspot a.jtitle[href]"))
                nxt = page.select_one("li.next:not(.disabled) a[href], a[rel=next]")
                if not nxt:
                    break
                url = urljoin(response.url, nxt["href"])
                if urlsplit(url).netloc != "jobs.universityofcalifornia.edu":
                    raise ValueError("Unexpected pagination link")
                params = None
            except (requests.RequestException, ValueError) as exc:
                errors.append(str(exc))
                break
    metrics.update(unique_postings=len(seen), review=list(review.values()))
    if errors:
        metrics.update(status="partial" if seen else "failed", error=errors[0][:250])
    return []

def scan_penn_medicine(session, source, metrics):
    url = source["known_url"]
    title = "Clinical Systems Analyst (Associate/Mid/Senior)"
    metrics["review"] = [{"title": title, "employer": source["name"], "url": url}]
    response = session.get(url, timeout=(5, 15))
    if response.status_code in (404, 410):
        metrics["review"] = []
        return []
    response.raise_for_status()
    page = BeautifulSoup(response.text, "html.parser")
    heading = page.select_one("h1")
    if not heading or "Clinical Systems Analyst" not in heading.get_text(" ", strip=True):
        raise ValueError("Posting identity unavailable")
    description = page.get_text(" ", strip=True)
    if NO_SPONSOR.search(description) or re.search(r"no longer accepting applications|position has been filled", description, re.I):
        metrics["review"] = []
    return []

def scan(session,s,metrics):
    kind=s.get("kind","workday")
    if kind=="greenhouse":
        return scan_greenhouse(session,s)
    if kind=="penn_medicine":
        return scan_penn_medicine(session,s,metrics)
    if kind=="uc_directory":
        return scan_uc_directory(session,s,metrics)
    if kind=="msu":
        return scan_msu(session,s,metrics)
    if kind=="michigan":
        return scan_michigan(session,s,metrics)
    return scan_workday(session,s,metrics)

def collect_source(source):
    metrics = {}
    with requests.Session() as session:
        session.headers.update({"User-Agent": "CapExemptJobFinder/0.3 (public vacancy research)"})
        try:
            rows = scan(session, source, metrics)
            return rows, {"employer": source["name"], "status": "success", "matches": len(rows), **metrics}
        except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
            return [], {"employer": source["name"], "status": "failed", "error": str(exc)[:300], **metrics}

def main():
    sources = json.loads(Path("sources.json").read_text())
    output = Path("vacancy-output")
    output.mkdir(exist_ok=True)
    jobs, coverage = [], []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for rows, report in pool.map(collect_source, (s for s in sources if s.get("kind") != "watch")):
            jobs.extend(rows)
            coverage.append(report)
    jobs.sort(key=lambda j:(-j["fit_score"],j["employer"],j["title"]))
    result={"checked_at":now(),"sources":coverage,"jobs":jobs}
    (output/"jobs.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"sources":coverage,"matches":len(jobs)},indent=2))
if __name__=="__main__":
    main()
