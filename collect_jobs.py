"""Small, conservative collector of public Workday vacancies. No login or paid API."""
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urljoin
from xml.etree import ElementTree as ET
from html import unescape
from datetime import date

import requests
from bs4 import BeautifulSoup
from discover_employers import TARGET

EXCLUDE = re.compile(r"\b(?:director|manager|principal|senior|lead|architect|intern|student|faculty|professor|help\s?desk)\b", re.I)
NO_SPONSOR = re.compile(r"(?:\bno (?:visa |immigration |h-?1b )?sponsorship\b|(?:not|unable to|cannot|will not|does not|do not)\s+(?:be\s+)?(?:provide|offer|consider|support|sponsor|eligible for|available for)\b.{0,80}\b(?:visa|sponsorship|h-?1b)\b|\b(?:visa|immigration|h-?1b)\s+sponsorship\b.{0,60}\b(?:not available|not offered|not provided|not supported|not eligible)\b|\b(?:without|without requiring)\s+(?:visa |immigration |employer )?sponsorship\b|\b(?:must|required to) (?:be|have)\b.{0,60}\b(?:u\.?s\.? citizen|security clearance|unrestricted work authorization)\b)", re.I)
SKILLS = {"Veeva/Vault":r"\b(?:veeva|sitevault|vault cdms)\b","API/integrations":r"\b(?:apis?|rest|integrations?)\b","SQL":r"\b(?:sql|mysql|database queries)\b","Linux":r"\b(?:linux|ssh|unix)\b","SSO/IAM":r"\b(?:sso|saml|oauth|ldap|identity management)\b","SaaS":r"\b(?:saas|enterprise applications?|application support)\b","Troubleshooting":r"\b(?:troubleshoot\w*|incident management|root cause|technical support)\b","Research systems":r"\b(?:clinical research|research systems|research informatics|ctms|edc)\b"}
QUERIES=("systems analyst","system analyst","application analyst","application support","technical support","integration analyst","research computing","research informatics","identity management","Veeva","systems administrator","application specialist","developer support")
def now():
    return datetime.now(timezone.utc).isoformat()
def classify(title, description):
    if not TARGET.search(title) or EXCLUDE.search(title) or NO_SPONSOR.search(description):
        return None
    skills=[name for name,pattern in SKILLS.items() if re.search(pattern,description,re.I)]
    if not skills:
        return None
    # Do not mistake benefits, EEO boilerplate or general H-1B references for an offer.
    return skills
def json_request(session, method, url, **kwargs):
    response=session.request(method,url,timeout=(10,30),**kwargs)
    response.raise_for_status()
    return response.json()
def scan_workday(session, s):
    api=f"https://{s['host']}/wday/cxs/{s['tenant']}/{s['site']}"
    candidates={}
    for query in QUERIES:
        offset=0
        while True:
            data=json_request(session,"POST",api+"/jobs",json={"appliedFacets":{},"limit":20,"offset":offset,"searchText":query})
            postings=data.get("jobPostings")
            if not isinstance(postings,list):
                raise ValueError("Unexpected job-list schema")
            for j in postings:
                path=j.get("externalPath","")
                if path.startswith("/job/") and TARGET.search(j.get("title","")) and not EXCLUDE.search(j.get("title","")):
                    candidates[path]=j
            offset+=len(postings)
            if not postings or offset>=int(data.get("total",0)):
                break
            if offset>=200:
                raise ValueError("Search returned over 200 records; narrow query")
            time.sleep(.25)
        time.sleep(.25)
    results=[]
    for path,j in candidates.items():
        data=json_request(session,"GET",api+path).get("jobPostingInfo")
        if not isinstance(data,dict):
            raise ValueError("Unexpected job-detail schema")
        desc=BeautifulSoup(data.get("jobDescription",""),"html.parser").get_text(" ",strip=True)
        if not desc:
            raise ValueError("Missing job description")
        title=data.get("title") or j["title"]
        skills=classify(title,desc)
        if skills:
            results.append({"title":title,"employer":s["name"],"location":data.get("location") or j.get("locationsText",""),
            "url":s["public_base"]+path,"posted_at":j.get("postedOn",""),"checked_at":now(),
            "sponsorship_status":"Unconfirmed — staff policy exists","policy_url":s["policy"],"policy_note":s["policy_note"],
            "skills":skills,"fit_score":len(skills)+3*("Veeva/Vault" in skills), "cap_basis":s.get("cap_basis",""), "cap_source":s.get("cap_source","")})
        time.sleep(.25)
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
        if not TARGET.search(title) or EXCLUDE.search(title):
            continue
        description=BeautifulSoup(unescape(j.get("content") or ""),"html.parser").get_text(" ",strip=True)
        if not description:
            raise ValueError("Missing Greenhouse job description")
        row=job_record(s,title,description,j.get("absolute_url",""),(j.get("location") or {}).get("name",""),updated=j.get("updated_at",""))
        if row:
            results.append(row)
    return results

def parse_michigan_feed(content):
    root=ET.fromstring(content)
    if root.tag!="rss" or root.find("channel") is None:
        raise ValueError("Unexpected Michigan RSS schema")
    return [(x.findtext("title",""),x.findtext("link",""),x.findtext("pubDate",""))
            for x in root.findall("./channel/item")]
def scan_michigan(session,s):
    response=session.get(s["feed"],timeout=(10,30),headers={"Accept":"application/rss+xml, application/xml, text/xml"})
    response.raise_for_status()
    try:
        entries=parse_michigan_feed(response.content)
    except ET.ParseError as exc:
        raise ValueError("Invalid Michigan feed XML") from exc
    results=[]
    seen=set()
    for title,raw,posted in entries:
        url=urljoin(s["public_base"],raw)
        if urlsplit(url).hostname!="careers.umich.edu" or not urlsplit(url).path.startswith("/job_detail/"):
            continue
        if url in seen or not TARGET.search(title) or EXCLUDE.search(title):
            continue
        seen.add(url)
        time.sleep(1)
        detail=session.get(url,timeout=(10,30),headers={"Accept":"text/html"})
        if detail.status_code in (404,410):
            continue
        detail.raise_for_status()
        soup=BeautifulSoup(detail.text,"html.parser")
        main=soup.find("main") or soup
        desc=main.get_text(" ",strip=True)
        if not re.search(r"\b(?:Job Opening ID|Job Detail)\b",desc,re.I):
            raise ValueError("Michigan job detail schema changed")
        dates=re.search(r"Posting Begin/End Date\s*(\d{1,2}/\d{1,2}/\d{4})\s*[-–]\s*(\d{1,2}/\d{1,2}/\d{4})",desc,re.I)
        # Be conservative: only report an opening with an unexpired listed end date.
        if not dates:
            continue
        end=datetime.strptime(dates.group(2),"%m/%d/%Y").date()
        if end<datetime.now(timezone.utc).date():
            continue
        row=job_record(s,title,desc,url,"Michigan",datetime.strptime(dates.group(1),"%m/%d/%Y").date().isoformat())
        if row:
            row["closing_date"]=end.isoformat()
            results.append(row)
    return results

def scan(session,s):
    kind=s.get("kind","workday")
    if kind=="greenhouse":
        return scan_greenhouse(session,s)
    if kind=="michigan":
        return scan_michigan(session,s)
    return scan_workday(session,s)

def main():
    sources=json.loads(Path("sources.json").read_text())
    output=Path("vacancy-output")
    output.mkdir(exist_ok=True)
    jobs,coverage=[],[]
    with requests.Session() as session:
        session.headers.update({"User-Agent":"CapExemptJobFinder/0.2 (public job listing research)","Accept":"application/json"})
        for s in sources:
            if s.get("kind")=="watch":
                continue
            try:
                found=scan(session,s)
                jobs.extend(found)
                coverage.append({"employer":s["name"],"status":"success","matches":len(found)})
            except (requests.RequestException,ValueError,TypeError,KeyError) as exc:
                coverage.append({"employer":s["name"],"status":"failed","error":str(exc)[:300]})
    jobs.sort(key=lambda j:(-j["fit_score"],j["employer"],j["title"]))
    result={"checked_at":now(),"sources":coverage,"jobs":jobs}
    (output/"jobs.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"sources":coverage,"matches":len(jobs)},indent=2))
if __name__=="__main__":
    main()
