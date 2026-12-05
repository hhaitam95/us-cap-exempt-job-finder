"""Small, conservative collector of public Workday vacancies. No login or paid API."""
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urljoin, urlunsplit, parse_qsl, urlencode
from zoneinfo import ZoneInfo
from html import unescape
from email.utils import parsedate_to_datetime

import requests
from bs4 import BeautifulSoup
from discover_employers import TARGET, ORG

EXCLUDE = re.compile(r"\b(?:director|manager|principal|senior|lead|architect|intern|student|faculty|professor|help\s?desk)\b", re.I)
NO_SPONSOR = re.compile(r"(?:\bno (?:visa |immigration |h-?1b )?sponsorship\b|(?:not|unable to|cannot|will not|does not|do not)\s+(?:be\s+)?(?:provide|offer|consider|support|sponsor|eligible for|available for)\b.{0,80}\b(?:visa|sponsorship|h-?1b)\b|\b(?:visa|immigration|h-?1b)\s+sponsorship\b.{0,60}\b(?:not available|not offered|not provided|not supported|not eligible)\b|\b(?:without|without requiring)\s+(?:visa |immigration |employer )?sponsorship\b|\b(?:must|required to) (?:be|have)\b.{0,60}\b(?:u\.?s\.? citizen|security clearance|unrestricted work authorization)\b)", re.I)
NO_SPONSOR = re.compile(NO_SPONSOR.pattern + r"|\b(?:sponsorship|visa sponsorship) (?:is|will be) unavailable\b|\b(?:does not|cannot|will not|unable to) sponsor (?:an? |employment |work |immigration )?(?:visas?|applicants?|candidates?)\b", re.I)
SKILLS = {"Veeva/Vault":r"\b(?:veeva|sitevault|vault cdms)\b","API/integrations":r"\b(?:apis?|rest|integrations?)\b","SQL":r"\b(?:sql|mysql|database queries)\b","Linux":r"\b(?:linux|ssh|unix)\b","SSO/IAM":r"\b(?:sso|saml|oauth|ldap|identity management)\b","SaaS":r"\b(?:saas|enterprise applications?|application support)\b","Troubleshooting":r"\b(?:troubleshoot\w*|incident management|root cause|technical support)\b","Research systems":r"\b(?:clinical research|research systems|research informatics|ctms|edc)\b"}
QUERIES=("systems analyst","system analyst","application analyst","application support","technical support","integration analyst","research computing","research informatics","identity management","Veeva","systems administrator","application specialist","developer support")
def now():
    return datetime.now(timezone.utc).isoformat()
EXTRA_TITLE = re.compile(r"\b(?:applications?\s+(?:and\s+data\s+)?(?:systems?\s+)?(?:analyst|administrator|specialist)|enterprise applications?\s+(?:developer\s+&\s+analyst|administrator)|technical services analyst|IT systems? specialist|clinical applications? specialist|research applications? analyst|systems? integration analyst)\b",re.I)
NO_SPONSOR = re.compile(NO_SPONSOR.pattern + r"|\bnot a sponsoring agency\b|\b(?:does not|will not|cannot|unable to)\s+(?:provide\s+)?(?:employment-based visa|visa|H-?1B)\s+sponsorship\b|\b(?:applicants?|candidates?)\s+should not expect\b.{0,80}\b(?:visa|sponsorship)\b|\b(?:must|required to)\s+(?:currently\s+)?(?:be\s+)?(?:authorized|authorised)\s+to work\b.{0,100}\bwithout\b.{0,30}\bsponsorship\b",re.I)
def relevant_title(title):
    # Multi-level vacancies are relevant when a lower level is explicitly offered.
    level = re.sub(r"\b(?:associate|junior|mid(?:-level)?|intermediate)\s*/\s*(?:(?:mid(?:-level)?|intermediate)\s*/\s*)?senior\b", "associate", title, flags=re.I)
    return bool((TARGET.search(title) or EXTRA_TITLE.search(title)) and not EXCLUDE.search(level))


# Technology relevance is separate from sponsorship and applicant qualifications.
DOMAIN_PATTERNS = (
    ("Vault RIM", 100, r"\b(?:veeva\s+(?:vault\s+)?rim|vault\s+(?:rim|registrations|submissions(?:\s+(?:archive|publishing))?)|veeva.{0,45}regulatory information management)\b"),
    ("Vault Safety", 100, r"\b(?:veeva\s+(?:vault\s+)?safety(?:docs)?|vault\s+safety(?:docs)?)\b"),
    ("Vault Platform", 98, r"\b(?:veeva\s+vault\s+platform|vault\s+platform|veeva\s+vault\s+(?:administrator|administration|configuration))\b"),
    ("Regulatory systems", 88, r"\b(?:regulatory\s+(?:information management|systems?|technology|applications?|software|database)|regulatory affairs systems?|electronic regulatory|e-?regulatory|ectd|submission publishing)\b"),
    ("Pharmacovigilance systems", 88, r"\b(?:pharmacovigilance\s+(?:systems?|technology|applications?|database|informatics)|drug safety\s+(?:systems?|technology|applications?|database)|safety database|oracle argus|argus safety|e2b\s*\(?r[23]\)?)\b"),
    ("Other Vault applications — transferable", 78, r"\b(?:sitevault|pennvault|vault\s+(?:clinical|cdms|edc|quality(?:docs)?|etmf|ctms|qms)|veeva\s+(?:clinical|cdms|edc|quality(?:docs)?|etmf|ctms|qms|sitevault))\b"),
    ("Vault — application unspecified", 73, r"\bveeva\s+vault\b"),
    ("Research systems — adjacent", 64, r"\b(?:clinical research systems?|research informatics|electronic research administration|era systems?|ctms|edc|etmf|esource|redcap|oncore|advarra|medidata rave|electronic trial master file)\b"),
)
TECH_DUTIES = re.compile(r"\b(?:systems?|applications?|software|platform|database|informatics|technology|technical|IT)\s+(?:analyst|administrator|engineer|specialist|support|consultant|management|configuration|implementation|integration)|\b(?:troubleshoot\w*|system administration|application support|system configuration|systems integration|software implementation|technical support|configure|configuring|system validation)\b",re.I)
TECH_TITLE = re.compile(r"\b(?:analyst|administrator|engineer|specialist|consultant|technologist|developer|application support|technical support)\b",re.I)
NONTECH_TITLE = re.compile(r"\b(?:physician|nurse|pharmacist|medical writer|case processor|case processing|clinical research coordinator|clinical research associate|sales|account executive)\b",re.I)
def domain_matches(title, description=""):
    text=title+" "+description
    return [(label,weight) for label,weight,pattern in DOMAIN_PATTERNS if re.search(pattern,text,re.I)]

def technical_candidate(title, description=""):
    if relevant_title(title):
        return True
    if EXCLUDE.search(title) or NONTECH_TITLE.search(title) or not TECH_TITLE.search(title):
        return False
    return bool(domain_matches(title,description) and TECH_DUTIES.search(title+" "+description))

def match_details(title, description=""):
    domains=domain_matches(title,description)
    direct=[label for label,score in domains if score>=98]
    labels=[label for label,_ in domains]
    priority=max((score for _,score in domains),default=45)
    # Generic references to Vault must not overstate direct product expertise.
    return {"domain_matches":labels,"match_tier":("Direct Vault specialization" if direct else "Regulatory / safety systems" if priority>=88 else "Transferable Vault" if priority>=73 else "Adjacent research technology" if priority>=64 else "General technical"),
            "domain_score":priority,"fit_score":priority+min(9,sum(bool(re.search(p,title+" "+description,re.I)) for p in SKILLS.values()))}


def classify(title, description):
    if re.search(r"\bclassified systems? administrator\b", title, re.I):
        return None
    if not technical_candidate(title,description) or NO_SPONSOR.search(description) or CLOSED.search(description):
        return None
    skills=[name for name,pattern in SKILLS.items() if re.search(pattern,title+' '+description,re.I)]
    skills=list(dict.fromkeys(skills+[label for label,_ in domain_matches(title,description)]))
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
        if technical_candidate(" ".join(title.split())):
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
        candidate = {"title": label, "employer": s["name"], "url": s["public_base"] + path, "source": "Employer requisition", "review_reason": "Official vacancy details not verified", "alternate_url": s.get("review_alternates", {}).get(slug,"") }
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
            "sponsorship_status":"Unconfirmed — verify vacancy sponsorship",
            "policy_url":s["policy"],"policy_note":s["policy_note"],
            "cap_basis":s.get("cap_basis","Unverified"),"cap_source":s.get("cap_source",""),
            "skills":skills,**match_details(title,description)}
def scan_greenhouse(session,s):
    data=json_request(session,"GET",f"https://boards-api.greenhouse.io/v1/boards/{s['board']}/jobs",params={"content":"true"})
    postings=data.get("jobs")
    if not isinstance(postings,list):
        raise ValueError("Unexpected Greenhouse schema")
    results=[]
    for j in postings:
        title=j.get("title","")
        description=BeautifulSoup(unescape(j.get("content") or ""),"html.parser").get_text(" ",strip=True)
        if not technical_candidate(title,description):
            continue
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
        if not technical_candidate(title):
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
        if not (technical_candidate(title) or generic):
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
    for query in ("Veeva", "regulatory systems", "clinical research systems", "research informatics", "systems analyst", "application support", "application analyst"):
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
                    summary = card.select_one(".jdesc")
                    desc = summary.get_text(" ",strip=True) if summary else ""
                    if urlsplit(target).scheme != "https" or not technical_candidate(title,desc):
                        continue
                    organization = card.select_one(".jloc")
                    if summary and NO_SPONSOR.search(summary.get_text(" ", strip=True)):
                        continue
                    review[target] = {"title": title, "employer": "UC · " + (organization.get_text(strip=True) if organization else "See posting"), "url": target, **match_details(title,desc)}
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


# Bulk discovery is independent of employer-site access. Results stay in the review
# queue until official vacancy and sponsorship information can be verified.
BULK_QUERIES=("Veeva Vault","Veeva RIM","Vault Safety","regulatory systems","pharmacovigilance systems","drug safety systems","Veeva SiteVault","clinical research systems","research informatics","electronic research administration","systems analyst","application analyst","applications analyst","application support","technical support engineer","integration analyst","research systems","systems administrator","identity management","product support engineer")
INSTITUTION_HINT = re.compile(r"\b(?:university|universities|college|hospital|health(?:care)?|medical|clinic|foundation|institute|research|laborator(?:y|ies)|nonprofit|non-profit|museum|school)\b",re.I)
CLOSED = re.compile(r"\b(?:no longer accepting applications|position has been filled|job is no longer available|posting has closed|applications are closed)\b",re.I)
def employer_key(name):
    return " ".join(re.findall(r"[a-z0-9]+", str(name).casefold()))
def employer_index():
    registry={}
    for s in json.loads(Path("sources.json").read_text()):
        if s.get("kind") not in {"yubhub","himalayas","csu_directory","uc_directory"}:
            registry[employer_key(s["name"])]=s
    # The third-party aggregate snapshot is discovery evidence only.
    for filename in ("aggregate_candidates.json","institution_candidates.csv"):
        path=Path("historical-context")/filename
        if not path.is_file():
            continue
        if path.suffix==".json":
            rows=json.loads(path.read_text()).get("candidates",[])
        else:
            import csv
            with path.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream))
        for row in rows:
            key=employer_key(row.get("employer_name",""))
            if key:
                registry.setdefault(key,{"name":row["employer_name"],"aggregate_hint":True})
    return registry

def safe_url(url):
    if not isinstance(url,str):
        return ""
    p=urlsplit(url)
    return url if p.scheme=="https" and p.hostname and not p.username and not p.password else ""

def normalized_url(url):
    p=urlsplit(url)
    query=urlencode([(k,v) for k,v in parse_qsl(p.query) if not k.lower().startswith("utm_") and k.lower() not in ("source","gh_src","lever-source")])
    if p.hostname and p.hostname.endswith(".myworkdayjobs.com") and "/job/" in p.path:
        return p.hostname+"/"+p.path.rsplit("/",1)[-1]
    return urlunsplit((p.scheme,p.netloc,p.path.rstrip("/"),query,""))

def bulk_review(title, company, url, description, source, registry, date_label="", location="", salary=""):
    if not technical_candidate(title,description) or not safe_url(url) or NO_SPONSOR.search(description) or CLOSED.search(description):
        return None
    if re.search(r"\b(?:active|current|required)\s+(?:secret|top secret|TS/SCI)\s+clearance\b", description,re.I):
        return None
    known=registry.get(employer_key(company))
    if not known and not INSTITUTION_HINT.search(company):
        return None
    skills=[name for name,pattern in SKILLS.items() if re.search(pattern,description,re.I)]
    if known and not known.get("aggregate_hint"):
        evidence="Exact configured employer name — see employer policy; role sponsorship unconfirmed"
    elif known:
        evidence="Exact historical candidate name — cap exemption and staff sponsorship unverified"
    else:
        evidence="Institution-name hint only — verify nonprofit/research status and sponsorship"
    return {"title":title,"employer":company,"url":url,"source":source,
            "review_reason":evidence,"policy_url":(known or {}).get("policy",""),
            "skills":skills,"location":location,"date_label":date_label,"salary":salary,
            **match_details(title,description)}

def parse_yubhub(data):
    # The public API reference documents search and pagination but its live response
    # must be checked in Actions. Accept explicit list envelopes, not arbitrary objects.
    if not isinstance(data,dict):
        raise ValueError("Unexpected YubHub search envelope")
    for key in ("jobs","results","items","data"):
        value=data.get(key)
        if isinstance(value,list):
            return value
        if isinstance(value,dict):
            for nested in ("jobs","results","items"):
                if isinstance(value.get(nested),list):
                    return value[nested]
    raise ValueError("Unexpected YubHub search schema: "+",".join(data.keys())[:200])

def scalar(obj,*keys):
    for k in keys:
        v=obj.get(k)
        if isinstance(v,str) and v.strip():
            return v.strip()
    return ""

def yubhub_fields(j):
    company=scalar(j,"companyName","company_name","employerName","employer_name","company","employer","organization")
    if not company:
        for key in ("company","employer","hiringOrganization","organization"):
            if isinstance(j.get(key),dict):
                company=scalar(j[key],"name","title","companyName")
                if company:
                    break
    title=scalar(j,"title","jobTitle","job_title","name")
    url=scalar(j,"sourceUrl","source_url","originalUrl","original_url","applyUrl","apply_url","applicationUrl","application_url","applicationLink","url","link")
    desc=scalar(j,"description","jobDescription","job_description","excerpt","summary")
    return title,company,url,desc

def scan_bulk_index(session,source,metrics):
    is_yub=source["kind"]=="yubhub"
    registry=employer_index()
    review={}
    seen=set()
    metrics.update(queries_completed=0,pages_fetched=0,unique_postings=0,title_matches=0,employer_matches=0,review=[],truncated_queries=[])
    errors=[]
    for q in BULK_QUERIES:
        completed=False
        for page in range(1,5):
            try:
                if is_yub:
                    # 30 requests/minute documented limit: no more than one every 2.2 seconds.
                    if metrics["pages_fetched"]:
                        time.sleep(2.2)
                    data=json_request(session,"GET","https://api.yubhub.co/search",params={"q":q,"country":"US","page":page,"perPage":50})
                    postings=parse_yubhub(data)
                else:
                    if metrics["pages_fetched"]:
                        time.sleep(1)
                    data=json_request(session,"GET","https://himalayas.app/jobs/api/search",params={"q":q,"country":"US","exclude_worldwide":"true","sort":"recent","employment_type":"Full Time","page":page})
                    postings=data.get("jobs")
                    if not isinstance(postings,list):
                        raise ValueError("Unexpected Himalayas jobs schema")
                metrics["pages_fetched"]+=1
                valid=0
                for j in postings:
                    if not isinstance(j,dict):
                        continue
                    if is_yub:
                        title,company,url,desc=yubhub_fields(j)
                        label=scalar(j,"firstSeen","first_seen","firstSeenAt","first_seen_at")
                        label="Provider first seen "+label[:10] if label else ""
                        location=scalar(j,"location","city","locationText")
                        salary=""
                    else:
                        title,company,url,desc=(scalar(j,"title"),scalar(j,"companyName"),scalar(j,"applicationLink"),scalar(j,"description","excerpt"))
                        if isinstance(j.get("expiryDate"),(int,float)) and j["expiryDate"]<=time.time():
                            continue
                        label="Provider updated "+datetime.fromtimestamp(j["pubDate"],timezone.utc).date().isoformat() if isinstance(j.get("pubDate"),(int,float)) else ""
                        location="Remote — US eligibility filter; relocation unconfirmed"
                        salary=(f"{j.get('currency') or ''} {j['minSalary']:,}–{j['maxSalary']:,} / {j.get('salaryPeriod') or 'annual'}" if isinstance(j.get("minSalary"),(int,float)) and isinstance(j.get("maxSalary"),(int,float)) else "")
                    if not title or not company or not safe_url(url):
                        continue
                    valid+=1
                    key=normalized_url(url)
                    if key in seen:
                        continue
                    seen.add(key)
                    if technical_candidate(title,desc):
                        metrics["title_matches"]+=1
                    desc=BeautifulSoup(unescape(desc),"html.parser").get_text(" ",strip=True)
                    item=bulk_review(title,company,url,desc, "YubHub (CC BY 4.0)" if is_yub else "Himalayas (remote jobs)",registry,label,location,salary)
                    if item:
                        review[key]=item
                if postings and not valid:
                    raise ValueError("Nonempty index page has no recognizable job fields; keys: "+",".join(postings[0].keys())[:200] if isinstance(postings[0],dict) else "Invalid job objects")
                metrics["unique_postings"]=len(seen)
                metrics["employer_matches"]=len(review)
                metrics["review"]=sorted(review.values(),key=lambda x:-x["fit_score"])
                total=data.get("totalCount",data.get("total"))
                if not postings or (isinstance(total,int) and page*len(postings)>=total):
                    completed=True
                    break
                if page==4:
                    metrics["truncated_queries"].append(q)
                # Search API page size varies. Use the actual API response to decide
                # exhaustion, not a guessed page length.
            except (requests.RequestException,ValueError,TypeError,KeyError,OverflowError) as exc:
                errors.append(f"{q}: {str(exc)[:180]}")
                break
        if completed:
            metrics["queries_completed"]+=1
        if errors:
            # Stop the provider after an access/rate/schema failure; preserve earlier results.
            break
    if errors or metrics["truncated_queries"]:
        metrics["status"]="partial" if metrics["pages_fetched"] else "failed"
        metrics["error"]="; ".join(errors)[:300] if errors else "Page budget reached; discovery is not exhaustive."
    return []

def scan_ku(session,s,metrics):
    response=session.get(s["public_base"],timeout=(10,25))
    response.raise_for_status()
    soup=BeautifulSoup(response.text,"html.parser")
    table=next((t for t in soup.find_all("table") if "Posting Title" in t.get_text(" ",strip=True) and "Review Begins" in t.get_text(" ",strip=True)),None)
    if not table:
        raise ValueError("KU staff list unavailable")
    entries={}
    for row in table.select("tr"):
        a=row.select_one('a[href*="/jobs/staff/"]')
        if a:
            url=urljoin(s["public_base"],a["href"])
            if urlsplit(url).hostname=="employment.ku.edu" and re.search(r"/\d+br/?$",url,re.I):
                entries[url]=a.get_text(" ",strip=True)
    metrics.update(unique_postings=len(entries),title_matches=0,descriptions_checked=0,refusals=0,review=[])
    found=[]
    for url,title in entries.items():
        if not relevant_title(title):
            continue
        metrics["title_matches"]+=1
        try:
            detail=session.get(url,timeout=(8,20))
            if detail.status_code in (404,410):
                continue
            detail.raise_for_status()
            page=BeautifulSoup(detail.text,"html.parser")
            desc=(page.find("main") or page).get_text(" ",strip=True)
            metrics["descriptions_checked"]+=1
            if NO_SPONSOR.search(desc) or CLOSED.search(desc):
                metrics["refusals"]+=1
                continue
            apply=next((a for a in page.find_all("a",href=True) if re.fullmatch(r"Apply to (?:this )?Job",a.get_text(" ",strip=True),re.I) and urlsplit(a["href"]).hostname=="sjobs.brassring.com"),None)
            if not apply:
                continue
            row=job_record(s,title,desc,url,"Kansas")
            if row:
                row["policy_note"]="KU policy requires a specialized bachelor's degree as the position minimum. Verify eligibility where equivalent experience is accepted."
                row["sponsorship_status"]="Unconfirmed — KU staff policy; verify degree requirement"
                found.append(row)
        except (requests.RequestException,ValueError) as exc:
            metrics["status"]="partial"
            metrics["error"]=str(exc)[:200]
            metrics["review"].append({"title":title,"employer":s["name"],"url":url,"source":"KU staff directory","review_reason":"Official detail unavailable"})
    return found

def scan_csu_directory(session,s,metrics):
    response=session.get(s["public_base"],timeout=(10,30))
    response.raise_for_status()
    soup=BeautifulSoup(response.text,"html.parser")
    if "Current opportunities" not in soup.get_text(" ",strip=True) and "Search results" not in soup.get_text(" ",strip=True):
        raise ValueError("CSU job directory unavailable")
    entries={}
    for a in soup.select('a[href*="/job/"]'):
        title=a.get_text(" ",strip=True)
        url=urljoin(response.url,a["href"])
        m=re.search(r"/job/(\d+)/",urlsplit(url).path)
        if m and title and urlsplit(url).hostname==urlsplit(s["public_base"]).hostname:
            entries[m[1]]=(title,url,a.find_parent("tr"))
    metrics.update(unique_postings=len(entries),title_matches=0,descriptions_checked=0,refusals=0,review=[])
    today=datetime.now(ZoneInfo("America/Los_Angeles")).date()
    for title,url,row in entries.values():
        if not relevant_title(title):
            continue
        metrics["title_matches"]+=1
        cols=row.find_all("td") if row else []
        campus=cols[1].get_text(" ",strip=True) if len(cols)>1 else "See posting"
        closing=cols[2].get_text(" ",strip=True) if len(cols)>2 else ""
        for fmt in ("%b %d, %Y","%B %d, %Y"):
            try:
                if datetime.strptime(closing,fmt).date()<today:
                    closing="expired"
                break
            except ValueError:
                pass
        if closing=="expired":
            continue
        reason="CSU directory listing — confirm campus policy and apply status"
        try:
            detail=session.get(url,timeout=(5,15))
            if detail.status_code in (404,410):
                continue
            detail.raise_for_status()
            desc=BeautifulSoup(detail.text,"html.parser").get_text(" ",strip=True)
            metrics["descriptions_checked"]+=1
            if NO_SPONSOR.search(desc) or CLOSED.search(desc):
                metrics["refusals"]+=1
                continue
        except (requests.RequestException,ValueError) as exc:
            reason="Official detail unavailable — check application status and sponsorship"
            metrics["status"]="partial"
            metrics["error"]=str(exc)[:200]
        metrics["review"].append({"title":title,"employer":"CSU · "+campus,"url":url,"source":"CSU systemwide directory","review_reason":reason,"date_label":"Listed closing date: "+closing if closing else ""})
    # The PageUp directory uses a More Jobs interface. Report first-page coverage
    # rather than silently pretending to have collected the entire system.
    if re.search(r"More Jobs\s+\d+",soup.get_text(" ",strip=True),re.I):
        metrics["status"]="partial"
        metrics["error"]=metrics.get("error","System directory first page only; more results available")
    if not entries:
        raise ValueError("CSU directory did not expose identifiable postings")
    return []

def scan(session,s,metrics):
    kind=s.get("kind","workday")
    if kind in {"yubhub","himalayas"}:
        return scan_bulk_index(session,s,metrics)
    if kind=="csu_directory":
        return scan_csu_directory(session,s,metrics)
    if kind=="ku":
        return scan_ku(session,s,metrics)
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


def researched_leads():
    """Dated web research only, never promote to verified openings."""
    rows=json.loads(Path("research_leads.json").read_text(encoding="utf-8"))
    today=datetime.now(timezone.utc).date().isoformat()
    result=[]
    for row in rows:
        if row["expires_at"]<today or not safe_url(row["url"]):
            continue
        description=row.get("description","")
        if not technical_candidate(row["title"],description) or NO_SPONSOR.search(description) or CLOSED.search(description):
            continue
        item={k:v for k,v in row.items() if k!="description"}
        item.update(match_details(row["title"],description))
        item["date_label"]="Researched "+row["researched_at"]+" — recheck before applying"
        result.append(item)
    return result

def main():
    sources = json.loads(Path("sources.json").read_text())
    output = Path("vacancy-output")
    output.mkdir(exist_ok=True)
    jobs, coverage = [], []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for rows, report in pool.map(collect_source, (s for s in sources if s.get("kind") != "watch")):
            jobs.extend(rows)
            coverage.append(report)
    manual=researched_leads()
    if manual:
        coverage.append({"employer":"Dated research leads","status":"manual","matches":0,"review":manual})
    jobs=list({normalized_url(j["url"]):j for j in jobs}.values())
    jobs.sort(key=lambda j:(-j["fit_score"],j["employer"],j["title"]))
    result={"checked_at":now(),"sources":coverage,"jobs":jobs}
    (output/"jobs.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"sources":coverage,"matches":len(jobs)},indent=2))
if __name__=="__main__":
    main()
