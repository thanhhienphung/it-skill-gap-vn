# -*- coding: utf-8 -*-
"""Select the independent 2026 test set and the development set (thesis sections 3.3.3 and 3.3.4).

- Time-based split (section 3.3.4):
  - Development set: every IT posting from January to August 2026. New skills are reviewed and the AI and data rules
    are written ONLY on this set, to avoid leakage.
  - Test set: about 100 postings from September to December 2026, sampled at random, spread evenly across sources and,
    within each source, across months. The set is LOCKED and used once for the final scoring.
  - September to December postings that are not in the test set are not part of the development set. They are used
    only for the demand analysis.
- Writes Label Studio tasks with the raw text and no pre-filled labels. Suggested labels are added in a separate
  file by processing/suggested_labels.py.

Usage: python src/processing/split_dataset.py [--n 100] [--seed 2026]
"""
import argparse
import hashlib
import json
import os
import random
import shutil
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR_DEFAULT = os.environ.get("KLTN_DATA") or os.path.join(ROOT, "data", "job_postings_2026")


DEV_MONTHS = range(1, 9)     # January to August 2026
TEST_MONTHS = range(9, 13)   # September to December 2026


def month_number(month):
    try:
        return int(month[5:7])
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=DATA_DIR_DEFAULT)
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--force", action="store_true", help="overwrite a locked test set (not recommended)")
    args = ap.parse_args()

    src = os.path.join(args.data_dir, "processed", "it_postings_2026.jsonl")
    out = os.path.join(args.data_dir, "evaluation")
    os.makedirs(out, exist_ok=True)
    test_path = os.path.join(out, "test_2026.jsonl")
    if os.path.exists(test_path) and not args.force:
        raise SystemExit(f"The test set is locked: {test_path}. It is not selected again, to avoid looking at the test before scoring.")

    docs = [json.loads(l) for l in open(src, encoding="utf-8")]
    dev = [d for d in docs if month_number(d.get("estimated_month")) in DEV_MONTHS]
    pool_test = [d for d in docs if month_number(d.get("estimated_month")) in TEST_MONTHS]
    strata = defaultdict(list)
    for d in pool_test:
        strata[(d["source"], d["estimated_month"][:7])].append(d)
    rng = random.Random(args.seed)
    total = len(pool_test)
    # Split the postings evenly across sources. Within each source, split by the share of postings in each month
    source_list = sorted({k[0] for k in strata})
    quota = {g: args.n // len(source_list) + (1 if i < args.n % len(source_list) else 0)
             for i, g in enumerate(source_list)}
    alloc = {}
    for g in source_list:
        ks = [k for k in strata if k[0] == g]
        n_g = sum(len(strata[k]) for k in ks)
        q = min(quota[g], n_g)
        a = {k: max(1, round(q * len(strata[k]) / n_g)) for k in ks}
        while sum(a.values()) > q:
            k = max(a, key=lambda x: a[x]); a[k] -= 1
        while sum(a.values()) < q:
            k = max(ks, key=lambda x: len(strata[x]) - a[x]); a[k] += 1
        alloc.update(a)
    test = []
    for k in sorted(strata):
        pool = sorted(strata[k], key=lambda d: d["id"])
        test += rng.sample(pool, min(alloc[k], len(pool)))
    test_ids = {d["id"] for d in test}

    def write_rows(path, rows):
        with open(path, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    write_rows(test_path, test)
    write_rows(os.path.join(out, "dev_2026.jsonl"), dev)
    tasks = [{"data": {"id": d["id"], "text": f"{d['title']}\n{d['body_text']}"}} for d in test]
    json.dump(tasks, open(os.path.join(out, "label_studio_tasks.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    shutil.copy(os.path.join(ROOT, "configs", "labelstudio_config.xml"),
                os.path.join(out, "label_studio_config.xml"))
    h = hashlib.sha256("\n".join(sorted(test_ids)).encode()).hexdigest()
    with open(os.path.join(out, "test_set_lock.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"Postings: {len(test)}\nseed: {args.seed}\nSHA-256 of the posting ID list: {h}\n"
                 "The test set is locked. Do not use it to review skills, write rules or edit the dictionary.\n")
    print(f"Test set (months 9 to 12): {len(test)} postings | development set (months 1 to 8): {len(dev)} postings | "
          f"not used for evaluation: {len(docs) - len(test) - len(dev)} postings | SHA-256 {h[:16]}...")
    for k in sorted(alloc):
        print(f"  {k[0]:11s} {k[1]}: {alloc[k]} / {len(strata[k])}")


if __name__ == "__main__":
    main()
