"""Independent, third-party aggregate discovery fallback. Never count as technical H-1B records."""
import csv
import gzip
import io
import json
from pathlib import Path
import requests
from discover_employers import ORG, TARGET

SOURCE="https://huggingface.co/datasets/locaihost/us-h1b-perm-employer-sponsors"
URL=SOURCE+"/resolve/main/employers.csv.gz"
def select(rows):
    results=[]
    for row in rows:
        name=row["employer_name"]
        title=row["top_job_title"]
        total=int(row["lca_certified_total"] or 0)
        if not ORG.search(name) or not total or "H-1B" not in row["visa_classes"].split(";"):
            # Values may contain whitespace after separators.
            if not ORG.search(name) or not total or "H-1B" not in [v.strip() for v in row["visa_classes"].split(";")]:
                continue
        results.append({"employer_name":name,"employer_state":row["employer_state"],
                        "aggregate_lca_count":total,"top_job_title":title,
                        "top_title_match":bool(TARGET.search(title)),
                        "cap_exempt_status":"Unverified — aggregate discovery only",
                        "source":SOURCE})
    return sorted(results,key=lambda x:(not x["top_title_match"],-x["aggregate_lca_count"],x["employer_name"]))
def main():
    response=requests.get(URL,timeout=(15,120))
    response.raise_for_status()
    with gzip.GzipFile(fileobj=io.BytesIO(response.content)) as stream:
        reader=csv.DictReader(io.TextIOWrapper(stream,encoding="utf-8-sig"))
        rows=select(reader)
    if not rows:
        raise ValueError("No aggregate candidates")
    out=Path("output");out.mkdir(exist_ok=True)
    (out/"aggregate_candidates.json").write_text(json.dumps({"source":SOURCE,"coverage":"2023-10-01 through 2026-06-30","warning":"Third-party DOL-derived employer aggregates: combined H-1B/H-1B1/E-3 certified counts for all titles, not technical H-1B counts; name hints only, employer aliases may be merged.","candidates":rows},ensure_ascii=False),encoding="utf-8")
    print(f"Third-party aggregate candidates: {len(rows)}")
if __name__=="__main__":
    main()
