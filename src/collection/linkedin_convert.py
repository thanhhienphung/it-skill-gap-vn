# -*- coding: utf-8 -*-
"""Convert LinkedIn postings saved from the browser into the format used for the other sites.

Input : linkedin_raw_<date>.jsonl saved from the browser
Output: data/job_postings_2026/raw/linkedin_browser.jsonl and raw_csv/linkedin_browser.csv

Usage (from the repository root):
  python src/collection/linkedin_convert.py path/to/linkedin_raw_2026-12-14.jsonl

Notes:
- LinkedIn shows only relative times ("2 weeks ago", "Reposted 5 days ago"), so the posting date is ESTIMATED as the
  collection date minus that interval. Column relative_time keeps the original text. "Reposted" is the date of
  the repost, not of the first post.
- The top of each posting was cut before "People you can reach out to" at collection time, so no personal names are
  stored. Emails and phone numbers are removed from descriptions as for the other sites.
"""
import csv
import datetime as dt
import json
import os
import re
import sys

from jobposting import remove_contacts

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(ROOT, "data", "job_postings_2026")

UNIT_DAYS = {"minute": 1 / 1440, "hour": 1 / 24, "day": 1, "week": 7, "month": 30, "year": 365}
HEADER_LABELS = {"Save", "Apply", "Easy Apply", "Remote", "Hybrid", "On-site", "Full-time", "Part-time",
                 "Contract", "Internship", "Temporary"}


def parse_header(header):
    lines = [l.strip() for l in header.split("\n") if l.strip()]
    k = next((i for i, l in enumerate(lines) if " · " in l and re.search(r"\bago\b", l)), None)
    out = {"company": "", "title": "", "location": "", "relative_time": "", "reposted": False,
           "employment_type": ", ".join(l for l in lines if l in HEADER_LABELS - {"Save", "Apply", "Easy Apply"})}
    if k is not None:
        parts = [p.strip() for p in lines[k].split(" · ")]
        out["location"] = parts[0]
        rel_time = next((p for p in parts if re.search(r"\bago\b", p)), "")
        out["relative_time"] = rel_time
        out["reposted"] = rel_time.lower().startswith("reposted")
        if k >= 2:
            out["company"], out["title"] = lines[k - 2], lines[k - 1]
    if not out["title"] and lines:  # short form: "Title" / "Company • Location (On-site)"
        out["title"] = lines[0]
        if len(lines) > 1 and " • " in lines[1]:
            out["company"], rest = lines[1].split(" • ", 1)
            out["location"] = out["location"] or re.sub(r"\s*\((On-site|Remote|Hybrid)\)\s*$", "", rest)
    return out


def estimate_date(rel_time, collected_at):
    m = re.search(r"(\d+)\s+(minute|hour|day|week|month|year)s?\s+ago", rel_time)
    if not m:
        return ""
    d0 = dt.datetime.fromisoformat(collected_at.replace("Z", "+00:00")).date()
    return (d0 - dt.timedelta(days=int(m.group(1)) * UNIT_DAYS[m.group(2)])).isoformat()


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
    out_rows = []
    for r in rows:
        h = parse_header(r.get("page_header", ""))
        out_rows.append({
            "title": h["title"], "company": h["company"],
            "posted_date": estimate_date(h["relative_time"], r["collected_at"]),
            "posted_date_estimated": True, "relative_time": h["relative_time"], "reposted": h["reposted"],
            "deadline": "", "industry": "", "seniority": "", "experience_months": None, "employment_type": h["employment_type"],
            "location": h["location"], "salary": "", "site_skill_tags": "",
            "description": remove_contacts(r.get("description", "")), "benefits": "",
            "source": "linkedin", "posting_id": r["posting_id"], "url": r["url"], "search_keyword": r.get("search_keyword", ""),
            "collected_at": r["collected_at"][:19].replace("T", " "),
        })
    os.makedirs(os.path.join(DATA_DIR, "raw"), exist_ok=True)
    os.makedirs(os.path.join(DATA_DIR, "raw_csv"), exist_ok=True)
    with open(os.path.join(DATA_DIR, "raw", "linkedin_browser.jsonl"), "w", encoding="utf-8") as fh:
        for r in out_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(DATA_DIR, "raw_csv", "linkedin_browser.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out_rows[0]))
        w.writeheader()
        w.writerows(out_rows)
    missing = sum(1 for r in out_rows if not r["title"] or not r["posted_date"])
    print(f"{len(out_rows)} postings -> raw/linkedin_browser.jsonl and raw_csv/linkedin_browser.csv, {missing} without a title or date")


if __name__ == "__main__":
    main()
