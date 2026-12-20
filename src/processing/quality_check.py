# -*- coding: utf-8 -*-
"""Data quality check after cleaning (gate before the test set is locked).

Reads : processed/all_postings.csv, processed/it_postings_2026.jsonl (written by merge_clean.py)
Writes: processed/quality_report.md
Exit code: 0 if both levels pass, 1 if only the test-set level passes, 2 if the test-set level fails.

The thresholds below are choices of the thesis, not an external standard. Change them in THRESHOLDS and record why.
Usage: python src/processing/quality_check.py [--data-dir ...]
"""
import argparse
import json
import os
import re
import sys
from collections import Counter

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR_DEFAULT = os.environ.get("KLTN_DATA") or os.path.join(ROOT, "data", "job_postings_2026")
sys.path.insert(0, os.path.dirname(__file__))
from merge_clean import EMAIL, PHONE_VN, HTML_TAG  # noqa: E402  (the same patterns used during cleaning)

MAIN_SOURCES = ("topcv", "careerviet")  # the two sources sampled evenly over the whole year (section 3.3)
THRESHOLDS = {
    "total_it_postings": 3000,         # 2026 IT postings kept
    "main_postings_per_month": 30,     # each month from January to June 2026, both main sources together (main gap period)
    "topcv_same_period": 30,           # TopCV each month from July to October 2026 (same-period comparison with VietJobs 2025)
    "test_pool": 150,                  # postings from September to December to select about 100 test postings
    "test_sources": 3,                 # sources with at least 10 postings from September to December
    "dev_set": 400,                    # postings from January to August (development set)
    "short_text_share": 0.10,          # maximum share of postings with text under 500 characters (warning only)
}
PASSED, NOT_PASSED = "PASSED", "NOT PASSED"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=DATA_DIR_DEFAULT)
    args = ap.parse_args()
    d = os.path.join(args.data_dir, "processed")
    all_postings = pd.read_csv(os.path.join(d, "all_postings.csv"), encoding="utf-8-sig", low_memory=False)
    posts = pd.DataFrame([json.loads(l) for l in open(os.path.join(d, "it_postings_2026.jsonl"), encoding="utf-8")])
    posts["month"] = pd.to_numeric(posts["estimated_month"].str[5:7], errors="coerce")
    results = []  # (level, passed, text); level: "lock" | "analysis" | False (warning only)

    def check(level, passed, text):
        results.append((level, bool(passed), text))

    n = len(posts)
    check("analysis", n >= THRESHOLDS["total_it_postings"],
          f"2026 IT postings kept: {n} (need >= {THRESHOLDS['total_it_postings']})")

    main_src = posts[posts.source.isin(MAIN_SOURCES)]
    short = [f"M{m}: {int((main_src.month == m).sum())}" for m in range(1, 7)
             if (main_src.month == m).sum() < THRESHOLDS["main_postings_per_month"]]
    check("analysis", not short, f"Two main sources (TopCV + CareerViet), each month from 1 to 6 >= "
          f"{THRESHOLDS['main_postings_per_month']} postings"
          + (f" - still short: {', '.join(short)}" if short else " - passed"))
    topcv = posts[posts.source == "topcv"]
    short = [f"M{m}: {int((topcv.month == m).sum())}" for m in range(7, 11)
             if (topcv.month == m).sum() < THRESHOLDS["topcv_same_period"]]
    check("analysis", not short, f"TopCV each month from 7 to 10 >= {THRESHOLDS['topcv_same_period']} postings "
          f"(same-period comparison with 2025)"
          + (f" - still short: {', '.join(short)}" if short else " - passed"))

    pool = posts[posts.month.between(9, 12)]
    enough_sources = sorted(k for k, v in Counter(pool.source).items() if v >= 10)
    check("lock", len(pool) >= THRESHOLDS["test_pool"], f"Postings from September to December for the test set: "
          f"{len(pool)} (need >= {THRESHOLDS['test_pool']})")
    check("lock", len(enough_sources) >= THRESHOLDS["test_sources"],
          f"Sources with >= 10 postings from September to December: {len(enough_sources)} "
          f"({', '.join(enough_sources)}), need >= {THRESHOLDS['test_sources']}")
    dev = posts[posts.month.between(1, 8)]
    check("lock", len(dev) >= THRESHOLDS["dev_set"], f"Development set (months 1 to 8): {len(dev)} postings "
          f"(need >= {THRESHOLDS['dev_set']})")

    check("lock", posts.month.notna().all(), f"Kept postings without a posting month: {int(posts.month.isna().sum())} (need = 0)")
    leaks = sum(bool(EMAIL.search(t or "") or PHONE_VN.search(t or "")) for t in posts.body_text)
    check("lock", leaks == 0, f"Postings that still contain contact details (email, phone number): {leaks} (need = 0)")
    html = sum(bool(HTML_TAG.search(t or "")) for t in posts.body_text)
    check("lock", html == 0, f"Postings that still contain HTML tags: {html} (need = 0)")
    dup_ids = int(posts.id.duplicated().sum())
    check("lock", dup_ids == 0, f"Repeated posting IDs in it_postings_2026: {dup_ids} (need = 0)")

    short_share = (posts.body_text.str.len() < 500).mean() if n else 0
    check(False, short_share <= THRESHOLDS["short_text_share"], f"Share of postings with text under 500 characters: "
          f"{short_share:.1%} (should be <= {THRESHOLDS['short_text_share']:.0%})")
    unknown = (posts.get("seniority_std", pd.Series(dtype=str)) == "Unknown").mean() if n else 0
    check(False, unknown <= 0.5, f"Share of postings with unknown seniority: {unknown:.1%} "
          f"(should be <= 50%, only affects the tables by seniority)")

    lock_ok = all(ok for m, ok, _ in results if m == "lock")
    analysis_ok = lock_ok and all(ok for m, ok, _ in results if m == "analysis")
    LEVEL = {"lock": "Before locking", "analysis": "Before analysis", False: "Warning"}
    L = ["# Data quality check (quality_check.py)", "",
         f"**Test set lock verdict: {PASSED if lock_ok else NOT_PASSED}**  ",
         f"**Trend analysis verdict: {PASSED if analysis_ok else NOT_PASSED + ' - collect more postings and run again from step 2'}**", "",
         "| Level | Result | Check |", "|---|---|---|"]
    L += [f"| {LEVEL[m]} | {'Passed' if ok else ('NOT PASSED' if m else 'Note')} | {text} |" for m, ok, text in results]
    L += ["", "## IT postings kept by month and source", "", "| Month | " + " | ".join(sorted(posts.source.unique())) + " | Total |",
          "|---" * (posts.source.nunique() + 2) + "|"]
    for m in range(1, 13):
        g = posts[posts.month == m]
        L.append(f"| {m} | " + " | ".join(str(int((g.source == s).sum())) for s in sorted(posts.source.unique()))
                 + f" | {len(g)} |")
    L += ["", f"Postings collected (every field, after removing repeated IDs): {len(all_postings)}. "
          f"IT postings: {int(all_postings.is_it.sum())}. 2026 IT postings grouped as duplicates across sources: "
          f"{int((all_postings.is_it & all_postings.in_year & ~all_postings.is_primary).sum())}."]
    open(os.path.join(d, "quality_report.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))
    sys.exit(0 if analysis_ok else (1 if lock_ok else 2))


if __name__ == "__main__":
    main()
