# -*- coding: utf-8 -*-
"""Collect IT job postings in Vietnam from Indeed and LinkedIn with the JobSpy library (python-jobspy).

Install: pip install -U python-jobspy
Usage  : python src/collection/jobspy_collect.py --site indeed
         python src/collection/jobspy_collect.py --site linkedin
Output : data/job_postings_2026/raw/<site>.jsonl (same format as crawl.py)
         raw_csv/<site>.csv with: python src/collection/crawl.py export

- Searches one keyword at a time, at most --per-keyword postings each (JobSpy returns about 1,000 per search).
- Resumable: saved postings (by posting ID) are skipped, finished keywords are listed in state/jobspy_<site>_done.txt.
- LinkedIn blocks bursts of requests (HTTP 429): the script pauses and retries, and pauses between keywords.
- The JobSpy email column is not stored, and emails and phone numbers are removed from descriptions.
"""
import argparse
import datetime as dt
import json
import os
import random
import sys
import time

import pandas as pd
from jobspy import scrape_jobs

from jobposting import remove_contacts

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(ROOT, "data", "job_postings_2026")

# Search keywords. The last five are Vietnamese job titles (developer, software engineer, software tester,
# data analysis, system administration), searched as written.
KEYWORDS = [
    "software engineer", "developer", "data engineer", "data analyst", "data scientist", "devops",
    "tester", "QA engineer", "frontend", "backend", "fullstack", "mobile developer", "AI engineer",
    "machine learning", "cloud engineer", "business analyst", "system administrator", "network engineer",
    "security engineer", "embedded software", "IT support", "product owner", "solution architect",
    "java", "python", ".net", "php", "react", "nodejs", "golang", "SAP", "ERP",
    "lập trình viên", "kỹ sư phần mềm", "kiểm thử phần mềm", "phân tích dữ liệu", "quản trị hệ thống",
]


def now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _text(x):
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return ""
    return str(x)


def to_record(r, site, kw):
    return {
        "title": _text(r.get("title")), "company": _text(r.get("company")),
        "posted_date": _text(r.get("date_posted"))[:10], "deadline": "",
        "industry": _text(r.get("company_industry")) or _text(r.get("job_function")),
        "seniority": _text(r.get("job_level")), "experience_months": None,
        "employment_type": _text(r.get("job_type")), "location": _text(r.get("location")),
        "salary": "", "site_skill_tags": _text(r.get("skills")),
        "description": remove_contacts(_text(r.get("description"))), "benefits": "",
        # drop the "li-" prefix so that LinkedIn IDs match the IDs saved from the browser (deduplicated in merge_clean.py)
        "source": site, "posting_id": _text(r.get("id")).removeprefix("li-"), "url": _text(r.get("job_url")),
        "search_keyword": kw, "tool": "jobspy", "collected_at": now(),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", choices=["indeed", "linkedin"], required=True)
    ap.add_argument("--per-keyword", type=int, default=1000, help="maximum postings per keyword")
    ap.add_argument("--keyword-pause", type=float, default=60, help="seconds to pause between keywords")
    ap.add_argument("--detail-pause", type=float, default=4,
                    help="LinkedIn: seconds to pause before each posting page")
    args = ap.parse_args()

    raw = os.path.join(DATA_DIR, "raw", f"{args.site}.jsonl")
    done_path = os.path.join(DATA_DIR, "state", f"jobspy_{args.site}_done.txt")
    os.makedirs(os.path.dirname(raw), exist_ok=True)
    os.makedirs(os.path.dirname(done_path), exist_ok=True)
    seen_ids = set()
    if os.path.exists(raw):
        seen_ids = {json.loads(l)["posting_id"] for l in open(raw, encoding="utf-8") if l.strip()}
    done_keywords = set(open(done_path, encoding="utf-8").read().splitlines()) if os.path.exists(done_path) else set()

    if args.site == "linkedin":
        # Postings saved from the browser count as collected and are not opened again
        browser_path = os.path.join(DATA_DIR, "raw", "linkedin_browser.jsonl")
        if os.path.exists(browser_path):
            seen_ids |= {json.loads(l)["posting_id"] for l in open(browser_path, encoding="utf-8") if l.strip()}
        # JobSpy opens every posting page back to back without pausing, so LinkedIn blocks it (HTTP 429).
        # Fix: skip postings already collected and pause a few seconds before each posting page.
        from jobspy.linkedin import LinkedIn
        _original_fetch = LinkedIn._fetch_details

        def _slow_fetch_details(self, job_id):
            if job_id in seen_ids:
                return {}
            time.sleep(random.uniform(args.detail_pause, args.detail_pause * 1.6))
            return _original_fetch(self, job_id)

        LinkedIn._fetch_details = _slow_fetch_details
        LinkedIn.delay = (10, 20)  # the default of 3 to 7 seconds between result pages is too fast and triggers HTTP 429

    def save(df, kw):
        n_new = 0
        with open(raw, "a", encoding="utf-8") as fh:
            for _, r in df.iterrows():
                rec = to_record(r, args.site, kw)
                if not rec["posting_id"] or rec["posting_id"] in seen_ids:
                    continue
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                seen_ids.add(rec["posting_id"])
                n_new += 1
        return n_new

    for kw in KEYWORDS:
        if kw in done_keywords:
            continue
        for attempt in range(4):
            try:
                kw_args = dict(site_name=[args.site], search_term=kw, results_wanted=args.per_keyword,
                               location="Vietnam", verbose=0)
                if args.site == "indeed":
                    kw_args["country_indeed"] = "Vietnam"
                else:
                    kw_args["fetch_description"] = True
                df = scrape_jobs(**kw_args)
                errors = (df.attrs or {}).get("errors") or {}
                if "429" in str(errors) and len(df) < args.per_keyword // 2 and attempt < 3:
                    # blocked part way: save what was returned, pause for a long time, then search this keyword again
                    save(df, kw)
                    print(f"[{now()}] {kw}: HTTP 429 after {len(df)} results, pausing 15 minutes before retrying", flush=True)
                    time.sleep(900)
                    continue
                break
            except Exception as e:  # network error or temporary block
                df, errors = pd.DataFrame(), {args.site: str(e)[:200]}
            print(f"[{now()}] {kw}: error {errors}, pausing {120 * (attempt + 1)} seconds before retrying", flush=True)
            time.sleep(120 * (attempt + 1))
        n_new = save(df, kw)
        print(f"[{now()}] {args.site} | {kw}: {len(df)} results, {n_new} new postings, total {len(seen_ids)} | errors: {errors or 'none'}", flush=True)
        if not errors:
            with open(done_path, "a", encoding="utf-8") as fh:
                fh.write(kw + "\n")
        time.sleep(args.keyword_pause + random.uniform(0, args.keyword_pause * 0.5))
    print(f"[{now()}] Done: {len(seen_ids)} postings -> {raw}")


if __name__ == "__main__":
    main()
