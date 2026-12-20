# -*- coding: utf-8 -*-
"""Merge, clean, filter IT postings and group duplicates (phase 1 of the research framework).

Input: data/job_postings_2026/raw/<source>.jsonl (written by src/collection/crawl.py and jobspy_collect.py)
Cleaning steps, in order:
  1. Merge the two LinkedIn collections (JobSpy and browser export) into one source "linkedin" and drop repeated
     posting IDs within a source.
  2. Clean text: strip HTML tags, decode HTML entities, remove invisible characters, normalise Unicode (NFC)
     and whitespace.
  3. Mask remaining contact details (email, Vietnamese phone numbers), a second safety layer after collection.
  4. Cut the benefits section so that only the description and requirements remain (as in VietJobs).
  5. Normalise seniority (seniority_std) and province or city (province).
  6. Keep IT postings, assign the month (TopCV estimated from the posting ID), keep the target year, drop very short
     postings and group duplicates across sources.
Output: data/job_postings_2026/processed/
  all_postings.csv         every posting with flags (IT, year, duplicate) for auditing
  it_postings_2026.jsonl   2026 IT postings without duplicates, used by every later step
  statistics.md            descriptive statistics (thesis table 4.4, figure 4.2)

Usage: python src/processing/merge_clean.py [--data-dir ...] [--year 2026]
"""
import argparse
import glob
import html
import json
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
import icain_utils  # noqa: E402  (skill dictionary and matcher of the ICAIN benchmark)

DATA_DIR_DEFAULT = os.environ.get("KLTN_DATA") or os.path.join(ROOT, "data", "job_postings_2026")
TAXONOMY = json.load(open(os.path.join(ROOT, "configs", "skills_taxonomy.json"), encoding="utf-8"))
GAZ = icain_utils.build_gazetteer(TAXONOMY)

# --------------------------------------------------------------------------- #
# Text cleaning and contact masking
# --------------------------------------------------------------------------- #
INVISIBLE_CHARS = re.compile(r"[\u200b-\u200f\u2060\ufeff\u00ad]")
HTML_TAG = re.compile(r"</?[a-zA-Z][^<>]{0,200}>")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_VN = re.compile(r"(?<![\w.\-])(?:\+84[ .\-]?|0)(?:3|5|7|8|9)\d(?:[ .\-]?\d){7}(?![\w\-])")
# Placeholder written into the posting text. Same length (15 characters) as the earlier placeholder, because the
# gold labels and model predictions use character offsets into that text.
MASK = "[INFO REDACTED]"


def clean_text(t):
    t = html.unescape(t or "")
    t = re.sub(r"<br\s*/?>|</p>|</li>|</div>|</h\d>", "\n", t, flags=re.I)
    t = HTML_TAG.sub(" ", t)
    t = unicodedata.normalize("NFC", INVISIBLE_CHARS.sub("", t)).replace("\r", "\n").replace("\xa0", " ")
    t = t.replace("\u00d0", "\u0110").replace("\u00f0", "\u0111")  # Icelandic eth is often typed by mistake for D with stroke
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def mask_contacts(t):
    """Return (masked text, number of masked spans)."""
    t, a = EMAIL.subn(MASK, t or "")
    t, b = PHONE_VN.subn(MASK, t)
    return t, a + b


# --------------------------------------------------------------------------- #
# Seniority and province normalisation
# The patterns below match Vietnamese and English words in the posting text, so they keep Vietnamese keywords.
# --------------------------------------------------------------------------- #
SENIORITY_PATTERNS = [  # checked in order; the posting title is checked before the site's seniority field
    ("Intern/Fresher", r"intern|thực tập|sinh viên|fresher|mới tốt nghiệp|entry level|graduate"),
    ("Lead/Manager", r"\blead\b|leader|trưởng|manager|quản lý|giám sát|\bhead\b|director|giám đốc|"
                     r"principal|architect|kiến trúc|phó phòng"),
    ("Middle", r"mid-senior"),  # LinkedIn "Mid-Senior level": a broad group, mapped to Middle
    ("Senior", r"senior|\bsr\b|cao cấp"),
    ("Junior", r"junior|\bjr\b"),
    ("Middle", r"middle|\bmid\b|mid-senior"),
]


def standard_seniority(title, seniority, experience_months):
    for text in (title, seniority):
        for label, pattern in SENIORITY_PATTERNS:
            if re.search(pattern, text or "", re.I):
                return label
    try:
        k = float(experience_months)
    except (TypeError, ValueError):
        return "Unknown"
    if k != k:  # NaN
        return "Unknown"
    return "Intern/Fresher" if k < 12 else "Junior" if k < 36 else "Middle" if k < 60 else "Senior"


def standard_province(location):
    d = unicodedata.normalize("NFC", (location or "").replace("\u00d0", "\u0110").replace("\u00f0", "\u0111").lower())
    found = [label for label, pattern in [("Ho Chi Minh City", r"hồ chí minh|ho chi minh|hcm|sài gòn|saigon|\bsg\b"),
                                          ("Hanoi", r"hà nội|ha noi|hanoi|\bhn\b"), ("Da Nang", r"đà nẵng|da nang")]
             if re.search(pattern, d)]
    if len(found) > 1:
        return "Multiple locations"
    if found:
        return found[0]
    if re.search(r"remote|từ xa", d):
        return "Remote"
    rest = re.sub(r"việt nam|vietnam|\bvn\b|not available|[\d\W_]", "", d)
    if not rest:  # empty, only "Vietnam", or only an area code such as "39, Vietnam"
        return "Unknown"
    return "Other province"


# --------------------------------------------------------------------------- #
# IT posting rules (patterns match Vietnamese and English posting text)
# --------------------------------------------------------------------------- #
IT_INDUSTRY = re.compile(r"\bIT\b|công nghệ thông tin|cntt|phần mềm|phần cứng|information technology|software|"
                         r"viễn thông|internet|online|thương mại điện tử", re.I)
IT_TITLE = re.compile(
    r"developer|lập trình|engineer|kỹ sư phần mềm|phần mềm|software|devops|\bsre\b|tester|\btest\b|\bqa\b|\bqc\b|"
    r"automation|data (analyst|engineer|scientist)|phân tích dữ liệu|kỹ sư dữ liệu|machine learning|\bai\b|\bml\b|"
    r"frontend|front-end|backend|back-end|fullstack|full-stack|full stack|mobile|android|\bios\b|flutter|react|"
    r"java|\.net|python|php|golang|node|system admin|quản trị hệ thống|network|mạng|cloud|security|bảo mật|"
    r"an toàn thông tin|database|\bdba\b|business analyst|\bba\b|product owner|scrum|solution architect|"
    r"kiến trúc (giải pháp|hệ thống|phần mềm)|it support|hỗ trợ kỹ thuật|helpdesk|game|unity|embedded|nhúng|"
    r"\berp\b|\bsap\b|odoo|salesforce|blockchain|web", re.I)
# Titles that contain the keywords above but are not IT jobs (sales, online marketing, ...)
NON_IT_TITLE = re.compile(r"kinh doanh|bán hàng|sales|telesales|marketing|livestream|tư vấn tuyển sinh|"
                          r"kế toán|giáo viên|phiên dịch|kỹ sư (xây dựng|cơ khí|điện|kết cấu|an toàn)|kiến trúc sư", re.I)


def count_skills(text):
    """Number of distinct skills that the ICAIN dictionary finds in a posting."""
    return len({e["canonical"] for e in icain_utils.gazetteer_match(text or "", GAZ)})


def is_it_posting(industry, title, n_skills, source):
    title_it = bool(IT_TITLE.search(title or "")) and not NON_IT_TITLE.search(title or "")
    industry_it = bool(IT_INDUSTRY.search(industry or ""))
    if source == "itviec":  # ITviec only lists IT jobs
        return True, "itviec"
    if title_it and (industry_it or n_skills >= 1):
        return True, "title+industry/skills"
    if industry_it and n_skills >= 3 and not NON_IT_TITLE.search(title or ""):
        return True, "industry+>=3_skills"
    return False, ""


# --------------------------------------------------------------------------- #
# Text used for skill extraction: drop the benefits section, as in VietJobs (description + requirements).
# The heading pattern matches Vietnamese and English section titles.
# --------------------------------------------------------------------------- #
BENEFITS_HEADING = re.compile(
    r"^\W*(quyền lợi|phúc lợi|chế độ đãi ngộ|đãi ngộ|benefits?( for you)?|why you'?ll love working here|"
    r"what we offer|we offer|thu nhập|địa điểm làm việc|thời gian làm việc|cách thức ứng tuyển|"
    r"hồ sơ (ứng tuyển|bao gồm)|ngành nghề:)\b", re.I | re.M)


def skill_text(description, source):
    t = description or ""
    if source == "itviec":  # ITviec starts with "Top 3 Reasons To Join Us": drop the promotional part
        k = t.find("The Job")
        if k > 0:
            t = t[k:]
    m = BENEFITS_HEADING.search(t, pos=int(len(t) * 0.2))
    return (t[: m.start()] if m else t).strip()


# --------------------------------------------------------------------------- #
# Duplicate detection
# --------------------------------------------------------------------------- #
def normalize_name(s):
    s = unicodedata.normalize("NFC", (s or "").lower())
    # company-type words in Vietnamese and English
    s = re.sub(r"công ty|cổ phần|tnhh|trách nhiệm hữu hạn|co\.?,? ?ltd\.?|jsc|corporation|corp\.?|\bvn\b|việt nam|vietnam",
               " ", s)
    return re.sub(r"[^\w]+", " ", s).strip()


def shingles(text, k=5):
    w = re.findall(r"\w+", (text or "").lower())
    return {" ".join(w[i:i + k]) for i in range(max(1, len(w) - k + 1))}


def jaccard(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def assign_duplicate_groups(df, threshold=0.7):
    """Same company + same title (after normalisation) + text similarity >= threshold: same group."""
    group = {}
    for _, g in df.groupby(["_company_key", "_title_key"]):
        idx = list(g.sort_values("posted_date").index)
        sh = {i: shingles(df.at[i, "body_text"]) for i in idx}
        for a_pos, a in enumerate(idx):
            if a in group:
                continue
            group[a] = a
            for b in idx[a_pos + 1:]:
                if b not in group and jaccard(sh[a], sh[b]) >= threshold:
                    group[b] = a
    return pd.Series(group)


# --------------------------------------------------------------------------- #
# Posting month estimated from the posting ID (TopCV)
# --------------------------------------------------------------------------- #
def month_from_id(df_topcv, bin_size=5000):
    """The posting date shown on the site can be the date the posting was refreshed, always >= the creation date.
    TopCV posting IDs grow with creation time, so the creation date of an ID range is estimated by the
    10% lowest quantile of the posting dates in that range, then made non-decreasing."""
    d = df_topcv[["id_number", "date"]].dropna().sort_values("id_number")
    if d.empty:
        return pd.Series(dtype="object")
    d["bin"] = d["id_number"] // bin_size
    q = d.groupby("bin")["date"].quantile(0.10).sort_index().cummax()
    m = df_topcv["id_number"] // bin_size
    q = q.reindex(range(int(m.min()), int(m.max()) + 1)).ffill().bfill()
    return m.map(q).dt.strftime("%Y-%m")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=DATA_DIR_DEFAULT)
    ap.add_argument("--year", type=int, default=2026, help="posting year to keep")
    args = ap.parse_args()
    out_dir = os.path.join(args.data_dir, "processed")
    os.makedirs(out_dir, exist_ok=True)

    rows = []
    for f in sorted(glob.glob(os.path.join(args.data_dir, "raw", "*.jsonl"))):
        for line in open(f, encoding="utf-8"):
            r = json.loads(line)
            r.pop("jobposting_raw", None)
            rows.append(r)
    if not rows:
        raise SystemExit("No data in raw/ yet.")
    df = pd.DataFrame(rows)
    n0 = len(df)
    # 1. LinkedIn is collected in two ways: merge into one source, prefer the JobSpy record (exact posting date)
    df["collected_via"] = df["source"]
    df["source"] = df["source"].replace({"linkedin_browser": "linkedin"})
    df["_priority"] = (df["collected_via"] != "linkedin_browser").astype(int)
    df = df.sort_values(["_priority", "collected_at"]).drop_duplicates(["source", "posting_id"], keep="last")
    df = df.reset_index(drop=True)
    # 2-3. Clean text, mask remaining contact details
    for c in ["title", "company", "description"]:
        df[c] = df[c].map(clean_text)
    masked = [mask_contacts(t) for t in df["description"]]
    df["description"] = [x[0] for x in masked]
    df["n_masked"] = [x[1] for x in masked]
    # 5. Seniority, province
    if "experience_months" not in df:
        df["experience_months"] = None
    df["seniority_std"] = [standard_seniority(a, b, c)
                           for a, b, c in zip(df["title"], df["seniority"], df["experience_months"])]
    df["province"] = df["location"].map(standard_province)

    # 4. Text used for skill extraction
    df["body_text"] = [skill_text(m, s) for m, s in zip(df["description"], df["source"])]
    df["missing_content"] = df["body_text"].str.len() < 200
    df["n_dictionary_skills"] = [count_skills(t) for t in df["body_text"]]
    it = [is_it_posting(a, b, c, d) for a, b, c, d in zip(df["industry"], df["title"], df["n_dictionary_skills"], df["source"])]
    df["is_it"] = [x[0] for x in it]
    df["it_reason"] = [x[1] for x in it]

    df["date"] = pd.to_datetime(df["posted_date"], errors="coerce")
    df["posted_month"] = df["date"].dt.strftime("%Y-%m")
    df["id_number"] = pd.to_numeric(df["posting_id"], errors="coerce")
    df["estimated_month"] = df["posted_month"]
    is_topcv = df["source"] == "topcv"
    if is_topcv.any():
        df.loc[is_topcv, "estimated_month"] = month_from_id(df[is_topcv]).values
    df["in_year"] = df["estimated_month"].str.startswith(str(args.year), na=False)

    df["_company_key"] = df["company"].map(normalize_name)
    df["_title_key"] = df["title"].map(normalize_name)
    df["duplicate_group"] = assign_duplicate_groups(df)
    df["is_primary"] = df.index == df["duplicate_group"]

    keep = df[df["is_it"] & df["in_year"] & ~df["missing_content"] & df["is_primary"]].copy()
    keep["id"] = keep["source"] + ":" + keep["posting_id"].astype(str)

    cols = ["source", "collected_via", "posting_id", "url", "title", "company", "industry", "seniority", "seniority_std",
            "location", "province", "n_masked", "posted_date",
            "posted_month", "estimated_month", "n_dictionary_skills", "is_it", "it_reason", "in_year",
            "missing_content", "duplicate_group", "is_primary", "collected_at"]
    df[cols].to_csv(os.path.join(out_dir, "all_postings.csv"), index=False, encoding="utf-8-sig")
    it_cols = ["id", "source", "collected_via", "posting_id", "url", "title", "company", "industry", "seniority",
               "seniority_std", "location", "province", "posted_date", "estimated_month", "body_text", "site_skill_tags"]
    keep[it_cols].to_csv(os.path.join(out_dir, "it_postings_2026.csv"), index=False, encoding="utf-8-sig")  # for Excel
    with open(os.path.join(out_dir, "it_postings_2026.jsonl"), "w", encoding="utf-8") as fh:
        for _, r in keep.iterrows():
            fh.write(json.dumps({k: (None if pd.isna(r[k]) else r[k]) for k in
                                 it_cols},
                                ensure_ascii=False, default=str) + "\n")

    # ---- Descriptive statistics ----
    y = args.year
    L = [f"# Job posting data statistics (written by merge_clean.py)", "",
         f"- Rows read: {n0}. After removing repeated posting IDs: {len(df)}",
         f"- IT postings: {int(df['is_it'].sum())}. IT postings from {y}: {int((df['is_it'] & df['in_year']).sum())}",
         f"- IT postings from {y} without enough content (< 200 characters): "
         f"{int((df['is_it'] & df['in_year'] & df['missing_content']).sum())}",
         f"- IT postings from {y} that duplicate another posting: {int((df['is_it'] & df['in_year'] & ~df['is_primary']).sum())}",
         f"- Remaining contact details masked at this step: {int(df['n_masked'].sum())}",
         f"- **Kept for analysis: {len(keep)} postings**", "", "## By source", "",
         "| Source | Collected | IT postings | IT postings %d | Kept |" % y, "|---|---|---|---|---|"]
    for s, g in df.groupby("source"):
        L.append(f"| {s} | {len(g)} | {int(g['is_it'].sum())} | {int((g['is_it'] & g['in_year']).sum())} | "
                 f"{int((keep['source'] == s).sum())} |")
    L += ["", "## Kept postings by month (estimated month) and source", ""]
    pv = keep.pivot_table(index="estimated_month", columns="source", values="id", aggfunc="count", fill_value=0)
    try:
        L.append(pv.to_markdown())
    except ImportError:  # tabulate is not installed
        L += ["```", pv.to_string(), "```"]
    for label, col in [("seniority (standardised)", "seniority_std"), ("province", "province")]:
        L += ["", f"## Kept postings by {label}", "", "| Group | Postings |", "|---|---|"]
        L += [f"| {k} | {v} |" for k, v in Counter(keep[col]).most_common()]
    L += ["", "## How IT postings were identified", ""]
    for k, v in Counter(keep["it_reason"]).most_common():
        L.append(f"- {k}: {v}")
    open(os.path.join(out_dir, "statistics.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
