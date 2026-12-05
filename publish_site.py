"""Prepare the public static site from a successful historical import, if available."""
import argparse
import csv
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

def build(source, dest, status, imported_at, jobs_file=Path('vacancy-data/jobs.json')):
    out = dest / "data"
    out.mkdir(parents=True, exist_ok=True)
    records, summary = [], {}
    available = (source / "institution_candidates.csv").is_file() and (source / "summary.json").is_file()
    if available:
        with (source / "institution_candidates.csv").open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                records.append({**row, "certified_lca_count": int(row["certified_lca_count"])})
        summary = json.loads((source / "summary.json").read_text(encoding="utf-8"))
        if summary.get("institution_candidates") != len(records):
            raise ValueError("Institution count does not match import summary")
        shutil.copyfile(source / "institution_candidates.csv", out / "institution_candidates.csv")
    else:
        (out / "institution_candidates.csv").unlink(missing_ok=True)
    vacancy = json.loads(jobs_file.read_text(encoding='utf-8')) if jobs_file.is_file() else {}
    aggregate_file=source / "aggregate_candidates.json"
    aggregate=json.loads(aggregate_file.read_text(encoding="utf-8")) if aggregate_file.is_file() and not available else {}
    watchlist=json.loads(Path("sources.json").read_text(encoding="utf-8"))
    result = {
        "published_at": datetime.now(timezone.utc).isoformat(),
        "import_available": available,
        "import_at": imported_at if available else None,
        "latest_import_status": "official blocked; aggregate fallback" if aggregate else status,
        "aggregate": aggregate,
        "watchlist": watchlist,
        "summary": summary,
        "employers": records,
        "jobs_connected": bool(vacancy),
        "jobs": vacancy.get("jobs", []),
        "job_sources": vacancy.get("sources", []),
        "jobs_checked_at": vacancy.get("checked_at"),
    }
    (out / "dashboard.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=Path("import-data"))
    p.add_argument("--dest", type=Path, default=Path("site"))
    p.add_argument("--status", default="not run")
    p.add_argument("--imported-at", default="")
    args = p.parse_args()
    build(args.source, args.dest, args.status, args.imported_at)
