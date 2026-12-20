# -*- coding: utf-8 -*-
"""Build a queue of IT postings ONLY from a site's sitemap, instead of sampling posting IDs at random.

Why: random ID sampling yields only about 5% IT postings, and the site limits the request rate (HTTP 429). The public
sitemap (declared in robots.txt) lists posting URLs with their titles, for example
/viec-lam/lap-trinh-vien-java/2310243.html. Postings in the 2026 ID range with an IT keyword in the title are kept.
Postings already opened (found in the log) are skipped. The previous queue is copied to state/full_queues/.

Usage: python src/collection/sitemap_it_queue.py --site topcv --id-min 1975000 [--delay 3]
"""
import argparse
import csv
import os
import random
import re
import shutil
import sys
import time
from datetime import datetime

import requests

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.environ.get("KLTN_DATA") or os.path.join(ROOT, "data", "job_postings_2026")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SITEMAP = {"topcv": "https://www.topcv.vn/sitemap/jobs.xml"}
# IT keywords in the URL slug of the posting title (Vietnamese and English words without accents, joined by hyphens).
# The filter is broad, merge_clean.py filters again more strictly.
IT_SLUG = re.compile(
    r"(^|-)(it|lap-trinh|lap-trinh-vien|developer|ky-su-phan-mem|phat-trien-phan-mem|software|tester|kiem-thu|"
    r"automation-test|qa-qc-phan-mem|qa-engineer|qa-tester|qc-tester|devops|cloud|aws|azure|data-engineer|data-analyst|"
    r"data-scientist|big-data|phan-tich-du-lieu|ky-su-du-lieu|ai-engineer|machine-learning|ml-engineer|deep-learning|llm|"
    r"computer-vision|nlp|frontend|front-end|backend|back-end|fullstack|full-stack|java|python|php|dotnet|net-developer|"
    r"c-sharp|golang|nodejs|reactjs|react-native|angular|vuejs|ios|android|mobile-developer|flutter|web-developer|"
    r"lap-trinh-web|wordpress|game-developer|unity|embedded|nhung|firmware|sysadmin|quan-tri-he-thong|quan-tri-mang|"
    r"network-engineer|bao-mat|security|cyber|pentest|sre|database|dba|sql|erp|sap|odoo|crm-developer|blockchain|ui-ux|"
    r"business-analyst|product-owner|scrum-master|tech-lead|technical-lead|technical-leader|cto|solution-architect|"
    r"cong-nghe-thong-tin|helpdesk|it-support|it-helpdesk|rpa|salesforce|shopify|laravel|spring|kotlin|swift|rust|scala|"
    r"bridge-system-engineer|brse|comtor|power-bi|bi-developer|data-warehouse|etl)(-|$)")
# Sales, consulting, marketing, accounting, recruiting, HR and customer care titles are dropped even when they
# contain "IT" or "data" (for example a telesales job that offers a ready-made "data" list)
EXCLUDE_SLUG = re.compile(r"(^|-)(sale|sales|telesale|telesales|kinh-doanh|tu-van|marketing|ke-toan|tuyen-dung|"
                       r"talent-acquisition|nhan-su|cham-soc-khach-hang|ban-hang)(-|$)")


def is_it_slug(slug):
    return bool(IT_SLUG.search(slug)) and not EXCLUDE_SLUG.search(slug)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="topcv", choices=list(SITEMAP))
    ap.add_argument("--id-min", type=int, required=True, help="smallest posting ID of 2026 (see crawl.py calibrate)")
    ap.add_argument("--id-max", type=int, default=10**9)
    ap.add_argument("--delay", type=float, default=3.0)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    s = requests.Session(); s.headers["User-Agent"] = UA
    idx = s.get(SITEMAP[args.site], timeout=60).text
    subs = re.findall(r"<loc>(.*?)</loc>", idx)
    print(f"{len(subs)} child sitemaps", flush=True)
    urls = {}
    for k, u in enumerate(subs, 1):
        for _ in range(4):
            r = s.get(u, timeout=60)
            if r.status_code != 429:
                break
            print("HTTP 429, waiting 120 seconds", flush=True); time.sleep(120)
        for loc in re.findall(r"<loc>(.*?)</loc>", r.text):
            m = re.search(r"/viec-lam/([^/]+)/(\d+)\.html", loc)
            if m and args.id_min <= int(m.group(2)) <= args.id_max:
                urls[int(m.group(2))] = (m.group(1), loc)
        if k % 20 == 0:
            print(f"{k}/{len(subs)} child sitemaps | 2026 postings: {len(urls)}", flush=True)
        time.sleep(args.delay)
    it = {i: loc for i, (slug, loc) in urls.items() if is_it_slug(slug)}
    log = os.path.join(DATA_DIR, "state", f"log_{args.site}.csv")
    opened = set()
    if os.path.exists(log):
        for row in csv.reader(open(log, encoding="utf-8")):
            m = re.search(r"/(\d+)\.html", row[0] if row else "")
            if m:
                opened.add(int(m.group(1)))
    todo = [loc for i, loc in it.items() if i not in opened]
    random.Random(args.seed).shuffle(todo)  # shuffled, so a partial run is still a random sample of IT postings
    q = os.path.join(DATA_DIR, "state", f"queue_{args.site}.txt")
    if os.path.exists(q):
        bk = os.path.join(DATA_DIR, "state", "full_queues")
        os.makedirs(bk, exist_ok=True)
        shutil.copy(q, os.path.join(bk, f"queue_{args.site}_id_sample.txt"))
    with open(q, "w", encoding="utf-8") as fh:
        fh.write(f"# {args.site} | sitemap, IT postings only, ID >= {args.id_min} | 2026 postings in sitemap: {len(urls)} | "
                 f"IT titles: {len(it)} | opened before: {len(it) - len(todo)} | created {datetime.now():%Y-%m-%d %H:%M:%S}\n")
        fh.writelines(l + "\n" for l in todo)
    print(f"2026 postings in sitemap: {len(urls)} | titles with an IT keyword: {len(it)} | still to open: {len(todo)} -> {q}")


if __name__ == "__main__":
    main()
