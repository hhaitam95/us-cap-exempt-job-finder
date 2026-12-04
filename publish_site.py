"""Prepare the public static site from a successful historical import, if available."""
import argparse
import csv
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

def build(source, dest, status, imported_at):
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
    result = {
        "published_at": datetime.now(timezone.utc).isoformat(),
        "import_available": available,
        "import_at": imported_at if available else None,
        "latest_import_status": status,
        "summary": summary,
        "employers": records,
        "jobs_connected": False,
        "jobs": [],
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
