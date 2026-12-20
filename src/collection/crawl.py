# -*- coding: utf-8 -*-
"""Collect 2026 IT job postings (TopCV, CareerViet, ITviec, TopDev, CareerLink, VietnamWorks, Glints, 123job).

The student obtained the sites' consent to collect data for research.
The crawler is polite: a single thread, a pause of several seconds between requests, robots.txt is respected, it stops
after repeated errors, it resumes after an interruption, and it stores only the posting content with personal contact
details removed.

Commands (from the repository root):

  python src/collection/crawl.py robots                    Save the robots.txt of every site as evidence
  python src/collection/crawl.py calibrate --site topcv    Probe posting dates by ID to find the 2026 ID range
  python src/collection/crawl.py sample --site topcv --id-min 1970000 --id-max 2375000 --rate 0.08
                                                           Build a random sample of posting IDs
  python src/collection/crawl.py listing --site itviec     Queue the postings currently listed (or from a sitemap)
  python src/collection/crawl.py run --site topcv --max 500
                                                           Download the queued postings, resuming where it stopped
  python src/collection/crawl.py status                    Show progress
  python src/collection/crawl.py export                    Export raw/<site>.jsonl to raw_csv/<site>.csv

Common options: --data-dir (default data/job_postings_2026), --delay (seconds, default 4, TopCV 7),
--only-night (run only from 22:00 to 06:00).
"""
import argparse
import csv
import gzip
import datetime as dt
import json
import os
import random
import re
import sys
import time
import urllib.robotparser

import requests

from jobposting import parse_posting, parse_posting_vnw

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR_DEFAULT = os.path.join(ROOT, "data", "job_postings_2026")

# Browser string plus the name of the research program, so that site owners can identify the crawler
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36 KLTN-UEH-research/1.0")
HEADERS = {"User-Agent": UA, "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8"}

SITES = {
    "topcv": {
        "base": "https://www.topcv.vn",
        "detail": "https://www.topcv.vn/viec-lam/x/{id}.html",   # TopCV redirects to the right URL while the ID exists
        "id_kind": "int",
        "delay": 7.0,   # TopCV returns HTTP 429 with 3 to 5 second pauses (pilot run 13/12/2026)
    },
    "careerviet": {
        "base": "https://careerviet.vn",
        "detail": "https://careerviet.vn/vi/tim-viec-lam/x.{id}.html",
        "id_kind": "hex",
    },
    "itviec": {
        "base": "https://itviec.com",
        "list": "https://itviec.com/it-jobs?page={page}",
        "link_re": r'href="((?:https://itviec\.com)?/it-jobs/[a-z0-9\-]+-\d+)',
    },
    "topdev": {
        "base": "https://topdev.vn",
        # The TopDev listing has no ?page= pagination (pilot run 13/12/2026),
        # so posting URLs come from the sitemap (about 2,500 active postings, every field)
        "sitemap": "https://topdev.vn/sitemap-jobs.xml",
        "sitemap_filter": "jobs_desc_vi",
        # The sitemap points to the Vietnamese pages /viec-lam/. The /detail-jobs/ page of the same posting has the full description
        "rewrite": ("/viec-lam/", "/detail-jobs/"),
        "link_re": r'<loc>(https://topdev\.vn/(?:detail-jobs|viec-lam)/[a-z0-9\-]+-\d+)</loc>',
    },
    "careerlink": {
        "base": "https://www.careerlink.vn",
        # The sitemap holds old and new postings of every field (checked 14/12/2026): sample at random with --rate,
        # merge_clean.py keeps the 2026 IT postings
        "sitemaps": ["https://www.careerlink.vn/sitemaps/sitemap1.xml.gz",
                     "https://www.careerlink.vn/sitemaps/sitemap2.xml.gz",
                     "https://www.careerlink.vn/sitemaps/sitemap3.xml.gz"],
        "sitemap_sample": True,
        "link_re": r'<loc>\s*(https://www\.careerlink\.vn/tim-viec-lam/[^<\s]+/\d+)\s*</loc>',
    },
    "vietnamworks": {
        "base": "https://www.vietnamworks.com",
        # The jobs.xml sitemap lists active postings of every field (about 7,700 postings, checked 14/12/2026).
        # Posting pages have no JobPosting in the server HTML, so they are read with parse_posting_vnw (Next.js data blocks).
        "sitemaps": ["https://www.vietnamworks.com/sitemap/jobs.xml"],
        "link_re": r'<loc>\s*(https://www\.vietnamworks\.com/[^<\s]+-jv)\s*</loc>',
    },
    "glints": {
        "base": "https://glints.com",
        # 48 sitemaps of Vietnam postings (sitemap_job_vn_1 to 48), every field, about 4,800 postings. English pages /vn/en/ are skipped.
        # Posting pages have JobPosting data (checked with a browser and Python on 14/12/2026)
        "sitemaps": [f"https://glints.com/sitemap_job_vn_{i}.xml" for i in range(1, 49)],
        "link_re": r'<loc>\s*(https://glints\.com/vn/opportunities/jobs/[^<\s]+/[0-9a-f\-]{36})\s*</loc>',
    },
    "123job": {
        "base": "https://123job.vn",
        # Two IT category pages (software, and hardware and networking), paginated with ?page= (checked 14/12/2026).
        # The URLs are the site's Vietnamese category slugs.
        "lists": ["https://123job.vn/nganh-nghe/vi%E1%BB%87c-l%C3%A0m-it-ph%E1%BA%A7n-m%E1%BB%81m?page={page}",
                  "https://123job.vn/nganh-nghe/vi%E1%BB%87c-l%C3%A0m-it-ph%E1%BA%A7n-c%E1%BB%A9ng-m%E1%BA%A1ng?page={page}"],
        "link_re": r'href="(https://123job\.vn/viec-lam/[^"?#]+)"',
    },
}


# --------------------------------------------------------------------------- #
# Utilities
# --------------------------------------------------------------------------- #
def now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _path(data_dir, *parts):
    path = os.path.join(data_dir, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


class Fetcher:
    """A polite download session: pauses between requests, retries with waits, stops after repeated errors."""

    def __init__(self, delay=3.0, only_night=False, max_consecutive_errors=20):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)
        self.delay = delay
        self.only_night = only_night
        self.max_err = max_consecutive_errors
        self.consecutive_err = 0
        self.robots = {}
        self.n = 0

    def _wait_night(self):
        while self.only_night:
            h = dt.datetime.now().hour
            if h >= 22 or h < 6:
                return
            print(f"[{now()}] Outside night hours, waiting 10 minutes...", flush=True)
            time.sleep(600)

    def allowed(self, url):
        base = re.match(r"https://[^/]+", url).group(0)
        if base not in self.robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                txt = self.s.get(base + "/robots.txt", timeout=30).text
                rp.parse(txt.splitlines())
            except requests.RequestException:
                rp = None  # robots.txt could not be read, so nothing is blocked
            self.robots[base] = rp
        rp = self.robots[base]
        return True if rp is None else rp.can_fetch(UA, url)

    def get(self, url):
        """Return (status, final_url, html). status is an HTTP code or an error string."""
        if not self.allowed(url):
            return "ROBOTS", url, ""
        self._wait_night()
        for attempt in range(3):
            time.sleep(self.delay + random.uniform(0, self.delay * 0.6))
            try:
                r = self.s.get(url, timeout=40, allow_redirects=True)
                self.n += 1
                if r.status_code in (429, 500, 502, 503, 504):
                    ra = r.headers.get("Retry-After", "")
                    wait = int(ra) if ra.isdigit() else (120, 300, 600)[attempt]
                    print(f"[{now()}] {r.status_code} at {url}, waiting {wait}s before retrying", flush=True)
                    time.sleep(wait)
                    continue
                self.consecutive_err = 0
                if r.content[:2] == b"\x1f\x8b":  # gzip-compressed sitemap
                    return r.status_code, r.url, gzip.decompress(r.content).decode("utf-8", "replace")
                return r.status_code, r.url, r.text
            except requests.RequestException as e:
                wait = 30 * (attempt + 1)
                print(f"[{now()}] Network error {type(e).__name__}, waiting {wait}s", flush=True)
                time.sleep(wait)
        self.consecutive_err += 1
        if self.consecutive_err >= self.max_err:
            raise SystemExit(f"Stopped: {self.max_err} errors in a row. Check the network or whether the site blocks requests.")
        return "ERR", url, ""


# --------------------------------------------------------------------------- #
# Command robots: save evidence
# --------------------------------------------------------------------------- #
def cmd_robots(args):
    f = Fetcher(delay=args.delay)
    day = dt.date.today().isoformat()
    for name, cfg in SITES.items():
        st, _, txt = f.get(cfg["base"] + "/robots.txt")
        out = _path(args.data_dir, "evidence", f"robots_{name}_{day}.txt")
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(f"# {cfg['base']}/robots.txt - downloaded at {now()} - HTTP {st}\n{txt}")
        print(name, st, "->", out)


# --------------------------------------------------------------------------- #
# Command calibrate: probe posting dates by posting ID
# --------------------------------------------------------------------------- #
def _id_str(site, i):
    return format(i, "X") if SITES[site]["id_kind"] == "hex" else str(i)


def _alive(site, id_str, final_url, html):
    if site == "topcv":
        # usual URL: /viec-lam/<slug>/<id>.html, brand page URL: .../<slug>-j<id>.html
        return re.search(rf"[/j]{id_str}\.html$", final_url) is not None and '"JobPosting"' in html
    if site == "careerviet":
        return id_str.upper() in final_url.upper() and '"JobPosting"' in html
    if site == "vietnamworks":
        return 'jobDescription' in html and "/410" not in final_url  # expired postings redirect to the 410 page
    return '"JobPosting"' in html


def cmd_calibrate(args):
    """Open evenly spaced IDs (and a few nearby IDs when one was removed) to read their posting dates."""
    site = args.site
    f = Fetcher(delay=args.delay)
    lo = args.id_min if args.id_min is not None else (1_940_000 if site == "topcv" else int("35B00000", 16))
    hi = args.id_max if args.id_max is not None else (2_400_000 if site == "topcv" else int("35CA0000", 16))
    out = _path(args.data_dir, "state", f"calibrate_{site}.csv")
    with open(out, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        for i in range(lo, hi + 1, args.step):
            for j in range(args.tries):  # try nearby IDs when the main ID was removed
                ids = _id_str(site, i + j * 7)
                st, url, html = f.get(SITES[site]["detail"].format(id=ids))
                if _alive(site, ids, url, html):
                    rec = parse_posting(html, site) or {}
                    w.writerow([ids, i + j * 7, rec.get("posted_date", ""), rec.get("industry", "")[:60], now()])
                    fh.flush()
                    print(ids, rec.get("posted_date"), rec.get("industry", "")[:40], flush=True)
                    break
            else:
                print(ids, "could not be opened", flush=True)
    print("Saved:", out)


# --------------------------------------------------------------------------- #
# Command sample: build the list of sampled posting IDs
# --------------------------------------------------------------------------- #
def cmd_sample(args):
    site = args.site
    if SITES[site].get("id_kind") is None:
        raise SystemExit("The sample command is only for topcv and careerviet (sites whose posting IDs grow over time).")
    lo, hi = args.id_min, args.id_max
    if lo is None or hi is None:
        raise SystemExit("--id-min and --id-max are required (see the output of the calibrate command).")
    rng = random.Random(args.seed)
    n = int((hi - lo + 1) * args.rate)
    ids = rng.sample(range(lo, hi + 1), n)
    out = _path(args.data_dir, "state", f"queue_{site}.txt")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(f"# {site} | IDs {lo}-{hi} | rate {args.rate} | seed {args.seed} | created {now()}\n")
        for i in ids:  # already shuffled, so a partial run is still a random sample
            fh.write(SITES[site]["detail"].format(id=_id_str(site, i)) + "\n")
    print(f"{n} posting IDs -> {out}")


# --------------------------------------------------------------------------- #
# Command listing: collect the URLs of active postings (listings or sitemaps)
# --------------------------------------------------------------------------- #
def cmd_listing(args):
    site = args.site
    cfg = SITES[site]
    if not any(k in cfg for k in ("list", "lists", "sitemap", "sitemaps")):
        raise SystemExit("The listing command is only for sites with a listing or a sitemap (itviec, topdev, careerlink, vietnamworks, glints, 123job).")
    f = Fetcher(delay=args.delay)
    out = _path(args.data_dir, "state", f"queue_{site}.txt")
    seen = set()
    if os.path.exists(out):
        seen = {l.strip() for l in open(out, encoding="utf-8") if l.startswith("http")}
    if "sitemap" in cfg:
        _listing_sitemap(f, cfg, out, seen, args.max_pages)
        return
    if "sitemaps" in cfg:
        _listing_sitemaps(f, site, cfg, out, seen, args)
        return
    new_total = 0
    with open(out, "a", encoding="utf-8") as fh:
        if not seen:
            fh.write(f"# {site} | active postings | created {now()}\n")
        for list_url in cfg.get("lists", [cfg.get("list")]):
          empty_pages = 0
          for page in range(1, args.max_pages + 1):
            st, _, html = f.get(list_url.format(page=page))
            links = [l if l.startswith("http") else cfg["base"] + l for l in re.findall(cfg["link_re"], html)]
            new = [l for l in dict.fromkeys(links) if l not in seen]
            for l in new:
                fh.write(l + "\n")
                seen.add(l)
            fh.flush()
            new_total += len(new)
            print(f"page {page}: HTTP {st}, {len(links)} links, {len(new)} new", flush=True)
            empty_pages = empty_pages + 1 if not new else 0
            if empty_pages >= 3:  # 3 pages in a row without new postings: the listing is exhausted
                break
    print(f"Added {new_total} URLs -> {out}")


def _listing_sitemap(f, cfg, out, seen, max_pages):
    st, _, idx = f.get(cfg["sitemap"])
    pages = [u for u in re.findall(r"<loc>([^<]+)</loc>", idx) if cfg["sitemap_filter"] in u][:max_pages]
    print(f"Sitemap: HTTP {st}, {len(pages)} child sitemaps", flush=True)
    new_total = 0
    with open(out, "a", encoding="utf-8") as fh:
        if not seen:
            fh.write(f"# sitemap {cfg['sitemap']} | active postings | created {now()}\n")
        for k, u in enumerate(pages, 1):
            _, _, xml = f.get(u)
            links = re.findall(cfg["link_re"], xml)
            if cfg.get("rewrite"):
                links = [l.replace(*cfg["rewrite"]) for l in links]
            new = [l for l in dict.fromkeys(links) if l not in seen]
            for l in new:
                fh.write(l + "\n")
                seen.add(l)
            fh.flush()
            new_total += len(new)
            if k % 10 == 0:
                print(f"{k}/{len(pages)} child sitemaps, {new_total} new URLs", flush=True)
    print(f"Added {new_total} URLs -> {out}")


def _listing_sitemaps(f, site, cfg, out, seen, args):
    """Read the child sitemaps directly. When a sitemap also holds old postings, sample at random with --rate."""
    links = []
    for u in cfg["sitemaps"]:
        st, _, xml = f.get(u)
        got = re.findall(cfg["link_re"], xml)
        print(f"{u}: HTTP {st}, {len(got)} postings", flush=True)
        links += got
    links = [l for l in dict.fromkeys(links) if l not in seen]
    rng = random.Random(args.seed)
    rng.shuffle(links)  # shuffled, so a partial run is still a random sample
    if cfg.get("sitemap_sample"):
        links = links[: int(len(links) * args.rate)]
    with open(out, "a", encoding="utf-8") as fh:
        if not seen:
            fh.write(f"# {site} | sitemap | rate {args.rate if cfg.get('sitemap_sample') else 1} | seed {args.seed} | created {now()}\n")
        for l in links:
            fh.write(l + "\n")
    print(f"Added {len(links)} URLs -> {out}")


# --------------------------------------------------------------------------- #
# Command export: write raw records to CSV (readable in Excel)
# --------------------------------------------------------------------------- #
def cmd_export(args):
    sites = [args.site] if args.site else list(SITES)
    for site in sites:
        src = os.path.join(args.data_dir, "raw", f"{site}.jsonl")
        if not os.path.exists(src):
            continue
        rows = [json.loads(l) for l in open(src, encoding="utf-8") if l.strip()]
        cols = list(dict.fromkeys(k for r in rows for k in r))
        out = _path(args.data_dir, "raw_csv", f"{site}.csv")
        with open(out, "w", newline="", encoding="utf-8-sig") as fh:  # utf-8-sig so that Excel reads accented text correctly
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            for r in rows:
                w.writerow({k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)
                            for k, v in r.items()})
        print(f"{site}: {len(rows)} postings -> {out}")


# --------------------------------------------------------------------------- #
# Command run: download the queued postings
# --------------------------------------------------------------------------- #
def _already_done(log_path):
    done = set()
    if os.path.exists(log_path):
        with open(log_path, encoding="utf-8") as fh:
            for row in csv.reader(fh):
                if row and row[0].startswith("http") and row[1] not in ("ERR", "ROBOTS"):
                    done.add(row[0])  # error rows do not count as done, so the next run retries them
    return done


def cmd_run(args):
    site = args.site
    q = _path(args.data_dir, "state", f"queue_{site}.txt")
    if not os.path.exists(q):
        raise SystemExit(f"Queue {q} not found. Run the sample command (topcv, careerviet) or the listing command (other sites) first.")
    queue = [l.strip() for l in open(q, encoding="utf-8") if l.startswith("http")]
    log_path = _path(args.data_dir, "state", f"log_{site}.csv")
    raw_path = _path(args.data_dir, "raw", f"{site}.jsonl")
    done = _already_done(log_path)
    todo = [u for u in queue if u not in done][: args.max]
    print(f"[{now()}] {site}: queue {len(queue)}, done {len(done)}, this run {len(todo)}", flush=True)
    f = Fetcher(delay=args.delay, only_night=args.only_night)
    deadline = time.time() + args.hours * 3600 if args.hours else None
    n_ok = 0
    with open(log_path, "a", newline="", encoding="utf-8") as lf, open(raw_path, "a", encoding="utf-8") as rf:
        lw = csv.writer(lf)
        for k, url in enumerate(todo, 1):
            if deadline and time.time() > deadline:
                print("The time limit was reached.")
                break
            st, final, html = f.get(url)
            id_str = re.search(r"([0-9A-Fa-f]+)\.html$|-(\d+)$", url)
            id_str = (id_str.group(1) or id_str.group(2)) if id_str else ""
            if site == "vietnamworks":
                m_vnw = re.search(r"-(\d+)-jv$", url)
                id_str = m_vnw.group(1) if m_vnw else ""
            if site in ("itviec", "123job", "glints") or not id_str:  # the posting ID is the last part of the URL
                id_str = url.rstrip("/").rsplit("/", 1)[-1]
            alive = st == 200 and _alive(site, id_str, final, html)
            rec = (parse_posting_vnw(html) if site == "vietnamworks" else parse_posting(html, site)) if alive else None
            if rec:
                rec.update({"source": site, "posting_id": id_str, "url": final, "collected_at": now()})
                rf.write(json.dumps(rec, ensure_ascii=False) + "\n")
                rf.flush()
                n_ok += 1
            lw.writerow([url, st, int(bool(rec)), rec.get("posted_date", "") if rec else "", now()])
            lf.flush()
            if k % 25 == 0:
                print(f"[{now()}] {k}/{len(todo)} | saved {n_ok}", flush=True)
    print(f"[{now()}] Run finished: {n_ok} postings saved to {raw_path}")


# --------------------------------------------------------------------------- #
# Command status
# --------------------------------------------------------------------------- #
def cmd_status(args):
    for site in SITES:
        q = os.path.join(args.data_dir, "state", f"queue_{site}.txt")
        lg = os.path.join(args.data_dir, "state", f"log_{site}.csv")
        nq = sum(1 for l in open(q, encoding="utf-8") if l.startswith("http")) if os.path.exists(q) else 0
        nd, nok = 0, 0
        if os.path.exists(lg):
            for row in csv.reader(open(lg, encoding="utf-8")):
                if row and row[0].startswith("http"):
                    nd += 1
                    nok += row[2] == "1"
        pct = f"{nd / nq * 100:.1f}%" if nq else "-"
        print(f"{site:11s} queue {nq:7d} | opened {nd:7d} ({pct}) | postings {nok:6d}")


def _posting_id(x):
    """Posting ID: decimal (TopCV) or hexadecimal (CareerViet). Write 0x... to force hexadecimal."""
    if x.lower().startswith("0x") or re.search(r"[A-Fa-f]", x):
        return int(x, 16)
    return int(x)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["robots", "calibrate", "sample", "listing", "run", "status", "export"])
    ap.add_argument("--site", choices=list(SITES))
    ap.add_argument("--data-dir", default=DATA_DIR_DEFAULT)
    ap.add_argument("--delay", type=float, default=None, help="minimum seconds between two requests (default 4, TopCV 7)")
    ap.add_argument("--only-night", action="store_true", help="run only from 22:00 to 06:00")
    ap.add_argument("--id-min", type=_posting_id)
    ap.add_argument("--id-max", type=_posting_id)
    ap.add_argument("--step", type=int, default=20000, help="calibrate: distance between probed IDs")
    ap.add_argument("--tries", type=int, default=3, help="calibrate: nearby IDs to try when a posting was removed")
    ap.add_argument("--rate", type=float, default=0.08, help="sample: share of IDs to sample")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-pages", type=int, default=200, help="listing: maximum number of listing pages")
    ap.add_argument("--max", type=int, default=10**9, help="run: maximum postings in this run")
    ap.add_argument("--hours", type=float, default=0, help="run: maximum hours (0 means no limit)")
    args = ap.parse_args()
    if args.cmd in ("calibrate", "sample", "listing", "run") and not args.site:
        ap.error("--site is required")
    if args.delay is None:
        args.delay = SITES.get(args.site or "", {}).get("delay", 4.0)
    {"robots": cmd_robots, "calibrate": cmd_calibrate, "sample": cmd_sample, "listing": cmd_listing,
     "run": cmd_run, "status": cmd_status, "export": cmd_export}[args.cmd](args)


if __name__ == "__main__":
    main()
