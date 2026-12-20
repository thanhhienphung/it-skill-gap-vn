# -*- coding: utf-8 -*-
"""Build a public index of the raw job postings without their content.

The raw postings (data/job_postings_2026/raw/*.jsonl) are not redistributed. This index lists, for every collected
record, where it came from and when, so the collection can be audited and re-collected with the crawler.

Usage (from the repository root):
    python src/collection/build_raw_index.py

Output: data/raw_index.csv with columns
    source, raw_file, posting_id, url, posted_date, collected_at, collection_method
"""
import argparse
import csv
import glob
import json
import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.environ.get("KLTN_DATA") or os.path.join(REPO_ROOT, "data", "job_postings_2026")
DEFAULT_OUTPUT = os.path.join(REPO_ROOT, "data", "raw_index.csv")
COLUMNS = ["source", "raw_file", "posting_id", "url", "posted_date", "collected_at", "collection_method"]


def collection_method(raw_file, record):
    """How a record was collected: the project crawler, the JobSpy library or a browser export."""
    if record.get("tool") == "jobspy":
        return "jobspy"
    if raw_file == "linkedin_browser":
        return "browser_export"
    return "crawler"


def build_index(data_dir):
    rows = []
    for path in sorted(glob.glob(os.path.join(data_dir, "raw", "*.jsonl"))):
        raw_file = os.path.splitext(os.path.basename(path))[0]
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                record = json.loads(line)
                rows.append({
                    "source": record.get("source") or raw_file,
                    "raw_file": raw_file,
                    "posting_id": record.get("posting_id", ""),
                    "url": record.get("url", ""),
                    "posted_date": record.get("posted_date") or "",
                    "collected_at": record.get("collected_at") or "",
                    "collection_method": collection_method(raw_file, record),
                })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", default=DEFAULT_DATA_DIR)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    rows = build_index(args.data_dir)
    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    per_file = {}
    for row in rows:
        per_file[row["raw_file"]] = per_file.get(row["raw_file"], 0) + 1
    print(f"{len(rows)} records -> {args.output}")
    for name, count in sorted(per_file.items()):
        print(f"  {name}: {count}")


if __name__ == "__main__":
    main()
