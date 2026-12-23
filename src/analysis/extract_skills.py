# -*- coding: utf-8 -*-
"""Skill extraction with configurations EXP01 to EXP07 (thesis section 3.4).

Splits (--split):
  icain : the 286 gold postings of the ICAIN paper (reference only)
  dev   : development set 2026 (evaluation/dev_2026.jsonl)
  test  : test set 2026 (evaluation/test_2026.jsonl), scored once
  all   : every IT posting of 2026 (processed/it_postings_2026.jsonl), used for the gap analysis

Usage (from the repository root):
  python src/analysis/extract_skills.py build --split test      Output: skills/predictions/<split>/EXP01..EXP07.jsonl
  python src/analysis/extract_skills.py review-list             Output: skills/review/review_list.csv (Qwen on dev)
  python src/analysis/extract_skills.py apply --config EXP06    Output: skills/posting_skills_<config>.csv

Model predictions come from src/models/run_models.py: skills/predictions/<split>/qwen.jsonl and phobert.jsonl.
For split icain the predictions of the paper are used (data/icain/predictions/qwen.jsonl, phobert.jsonl).

Configurations (thesis table 3.5):
  EXP01 base dictionary only. EXP02 Qwen3-8B only. EXP03 PhoBERT only.
  EXP04 = dictionary plus every skill outside the dictionary returned by Qwen3-8B (no filter)
  EXP05 = EXP04 without skills that do not appear verbatim in the posting
  EXP06 = EXP05 plus the review results (updated dictionary, block list). Unreviewed names are kept and
          flagged "pending_review".
  EXP06b = EXP06 without unreviewed names (secondary report)
  EXP07 = EXP06 plus four rules for the AI and data group (thesis section 3.4.3)

Dictionary matching (--matching):
  icain   : the matcher of the ICAIN paper. Used for the comparison of EXP01 to EXP07 (default of build)
  checked : name_matching.py, with checks for names that look like ordinary words. Used for the gap analysis
            (default of apply). build writes to skills/predictions/<split>_checked/
"""
import argparse
import copy
import json
import os
import re
from collections import Counter, defaultdict

import sys  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # src/ for common, icain_utils
from common import (MAIN_CONFIG, SPLIT_FILES, load_split, DATA_DIR, ICAIN_DIR, icain_utils, read_csv, read_jsonl, write_csv, write_jsonl,
                    data_path, taxonomy_aliases, load_base_taxonomy)
import name_matching

MATCHERS = {"icain": icain_utils.gazetteer_match, "checked": name_matching.match}

REVIEW_FILE = os.path.join(DATA_DIR, "skills", "review", "review_list.csv")

# --------------------------------------------------------------------------- #
# Loading data
# --------------------------------------------------------------------------- #
SPLIT_FILES_BY_NAME = SPLIT_FILES


def load_postings(split):
    """Return a list of {"id", "text", ...} (see common.load_split)."""
    return load_split(split)


def load_predictions(split, model):
    """Predictions of Qwen or PhoBERT (run on Colab). Return a dict id -> entities, or None."""
    if split == "icain":
        path = os.path.join(ICAIN_DIR, "predictions", f"{model}.jsonl")
    else:
        path = os.path.join(DATA_DIR, "skills", "predictions", split, f"{model}.jsonl")
    if not os.path.exists(path):
        return None
    predictions = {d["id"]: d.get("entities", []) for d in read_jsonl(path)}
    # Qwen: long outputs are cut at the 1,024 token limit (same limit as the ICAIN paper), which breaks the JSON
    # and leaves the posting empty. By default the skill items written in full before the cut are recovered.
    # Set KLTN_QWEN_STRICT_PARSE=1 to parse strictly as in ICAIN.
    raw_path = os.path.join(os.path.dirname(path), "qwen_raw.jsonl")
    if model == "qwen" and split != "icain" and os.path.exists(raw_path) and os.environ.get("KLTN_QWEN_STRICT_PARSE") != "1":
        n_recovered = 0
        for d in read_jsonl(raw_path):
            if not predictions.get(d["id"]) and d.get("raw"):
                recovered = recover_truncated_json(d["raw"])
                if recovered:
                    predictions[d["id"]], n_recovered = recovered, n_recovered + 1
        if n_recovered:
            print(f"  Qwen ({split}): recovered skills from {n_recovered} truncated outputs")
    return predictions


SKILL_ITEM = re.compile(r'\{\s*"span"\s*:\s*"((?:[^"\\]|\\.)*)"\s*,\s*"start_char"\s*:\s*(-?\d+)\s*,\s*"end_char"\s*:\s*(-?\d+)'
                        r'\s*,\s*"category"\s*:\s*"([a-z_]+)"\s*(?:,\s*"canonical"\s*:\s*"((?:[^"\\]|\\.)*)"\s*)?\}')


def recover_truncated_json(raw):
    """Collect the complete {"span", "start_char", "end_char", "category", "canonical"} items of a truncated JSON string."""
    out = []
    for m in SKILL_ITEM.finditer(raw):
        try:  # skip only the item with a bad escape sequence (for example "\L")
            span = json.loads(f'"{m.group(1)}"')
            canon = json.loads(f'"{m.group(5)}"') if m.group(5) is not None else span
        except json.JSONDecodeError:
            continue
        out.append({"text": span, "start": int(m.group(2)), "end": int(m.group(3)), "category": m.group(4),
                    "canonical": canon})
    return out


# --------------------------------------------------------------------------- #
# Review: updated dictionary and block list
# --------------------------------------------------------------------------- #
def load_review_decisions():
    """Read the review file. Column decision: 'correct' (add to the dictionary) or 'wrong' (block)."""
    added, blocked = {}, set()
    if not os.path.exists(REVIEW_FILE):
        return added, blocked
    for r in read_csv(REVIEW_FILE):
        decision = (r.get("decision") or "").strip().lower()
        key = r["name"].strip().lower()
        if decision in ("correct", "c", "1", "x"):
            added[key] = ((r.get("corrected_canonical") or r["name"]).strip(),
                          (r.get("corrected_category") or r["category"]).strip(),
                          [s.strip() for s in (r.get("surface_form") or "").split("|") if s.strip()])
        elif decision in ("wrong", "w", "0"):
            blocked.add(key)
    return added, blocked


def updated_taxonomy(base_taxonomy, added):
    """Dictionary version 2 = base dictionary plus the names accepted by the reviewer."""
    tax = copy.deepcopy(base_taxonomy)
    for key, (canon, category, surface_forms) in added.items():
        if category not in tax:
            continue
        aliases = tax[category].setdefault(canon, [])
        for s in set([key] + [c.lower() for c in surface_forms]):
            if s != canon.lower() and s not in aliases:
                aliases.append(s)
    return tax


# --------------------------------------------------------------------------- #
# Improvements for the AI and data group (EXP07, section 3.4.3)
# --------------------------------------------------------------------------- #
# 1. Generic terms: accepted only when the context check passes. Specific technologies (Spark, PyTorch...) are always kept.
GENERIC_AI = {"Machine Learning", "Deep Learning", "NLP", "Computer Vision", "Generative AI", "LLM",
              "Data Engineering", "Data Analysis", "Data Science", "Data Pipeline", "Data Warehouse", "Data Mining",
              "Big Data", "ETL", "Reinforcement Learning", "Recommendation System", "Statistics", "MLOps"}
# 2. Abbreviations and Vietnamese terms mapped to the canonical name. Short abbreviations (ML, DL) need an
#    AI or data hint word nearby. The Vietnamese strings match the posting text and must stay as they are.
AI_SURFACE_FORMS = {
    "Machine Learning": ["học máy", "ml"], "Deep Learning": ["học sâu", "dl"],
    "NLP": ["xử lý ngôn ngữ tự nhiên", "natural language processing"],
    "Computer Vision": ["thị giác máy tính", "xử lý ảnh", "image processing"],
    "Data Analysis": ["phân tích dữ liệu", "data analytics"], "Data Engineering": ["kỹ thuật dữ liệu"],
    "Data Warehouse": ["kho dữ liệu", "data warehousing"], "Big Data": ["dữ liệu lớn"],
    "Generative AI": ["genai", "gen ai", "ai tạo sinh"], "LLM": ["llms", "large language model", "large language models",
                                                                "mô hình ngôn ngữ lớn"],
    "Statistics": ["thống kê", "statistical analysis"],
}
SHORT_ABBREVIATIONS = {"ml", "dl"}
# Hint words in English and Vietnamese (matched against the posting text).
AI_HINT_WORDS = ("ai", "data", "dữ liệu", "model", "mô hình", "python", "learning", "nlp", "vision", "analytics")
# 3. Context: inside the requirements section, or near words that describe what the candidate must know.
#    The Vietnamese words match the posting text and must stay as they are.
REQUIREMENTS_HEADING = re.compile(r"(yêu cầu|requirements?|qualifications?|what you need|what we.re looking for|"
                                  r"kỹ năng|skills?|must have|nice to have|ưu tiên)", re.I)
REQUIREMENT_WORDS = ("kinh nghiệm", "thành thạo", "sử dụng", "biết", "hiểu biết", "kiến thức", "nắm vững", "am hiểu",
                     "experience", "proficient", "proficiency", "knowledge", "familiar", "hands-on", "skilled",
                     "expertise", "strong", "solid", "ưu tiên", "preferred", "plus")


def requirements_start(text):
    """Start position of the requirements section of a posting (or None)."""
    for m in REQUIREMENTS_HEADING.finditer(text):
        line_start = text.rfind("\n", 0, m.start()) + 1
        if m.start() - line_start <= 6:  # count only a heading (start of a line)
            return m.start()
    return None


def context_ok(text, s, e, requirements_pos, window=60):
    if requirements_pos is not None and s >= requirements_pos:
        return True
    around = text[max(0, s - window):e + window].lower()
    return any(w in around for w in REQUIREMENT_WORDS)


def add_ai_skills(text, ents):
    """Add AI and data skills written as abbreviations or in Vietnamese that the dictionary does not cover."""
    occupied = [False] * len(text)
    for x in ents:
        if x.get("start", -1) >= 0:
            for i in range(x["start"], min(x["end"], len(text))):
                occupied[i] = True
    added = []
    for canon, forms in AI_SURFACE_FORMS.items():
        for s in forms:
            for m in re.finditer(r"(?<![\w])" + re.escape(s) + r"(?![\w])", text, re.I):
                a, b = m.start(), m.end()
                if any(occupied[a:b]):
                    continue
                if s in SHORT_ABBREVIATIONS:
                    near = text[max(0, a - 40):b + 40].lower()
                    if not any(g in near for g in AI_HINT_WORDS):
                        continue
                added.append({"start": a, "end": b, "text": text[a:b], "canonical": canon,
                              "category": "ai_data_technology", "source": "ai_rule"})
                for i in range(a, b):
                    occupied[i] = True
    return ents + added


def filter_generic_ai(text, ents):
    req_pos = requirements_start(text)
    out = []
    for x in ents:
        if x.get("canonical") in GENERIC_AI and x.get("start", -1) >= 0 and not context_ok(text, x["start"], x["end"], req_pos):
            continue
        out.append(x)
    return out


# --------------------------------------------------------------------------- #
# Combining the parts into configurations
# --------------------------------------------------------------------------- #
def appears_verbatim(text, x):
    span = (x.get("text") or "").strip()
    return bool(span) and span.lower() in text.lower()


def is_new_skill(x, a2c):
    """A skill returned by the LLM that is NOT in the dictionary (by surface text or canonical name)."""
    return (x.get("text") or "").strip().lower() not in a2c and (x.get("canonical") or "").strip().lower() not in a2c


def remove_overlaps(dict_ents, new_ents):
    """Drop new skills that overlap a position already matched by the dictionary."""
    taken = [(x["start"], x["end"]) for x in dict_ents]
    out = []
    for x in new_ents:
        s, e = x.get("start", -1), x.get("end", -1)
        if s >= 0 and any(s < b and a < e for a, b in taken):
            continue
        out.append(x)
    return out


def normalize_new(x):
    y = dict(x)
    y["canonical"] = (x.get("canonical") or x.get("text") or "").strip()
    y.setdefault("category", "UNK")
    return y


def build_configurations(doc, gaz1, a2c1, gaz2, a2c2, blocked, qwen_predictions, phobert_predictions,
                         match=icain_utils.gazetteer_match):
    text = doc["text"]
    dict_ents = match(text, gaz1)
    out = {"EXP01": dict_ents}
    qwen = None if qwen_predictions is None else qwen_predictions.get(doc["id"], [])
    if phobert_predictions is not None:
        out["EXP03"] = phobert_predictions.get(doc["id"], [])
    if qwen is None:
        return out
    qwen = icain_utils.repair_offsets(text, [dict(x) for x in qwen])
    out["EXP02"] = qwen
    new = remove_overlaps(dict_ents, [normalize_new(x) for x in qwen if is_new_skill(x, a2c1)])
    out["EXP04"] = dict_ents + new
    new_verbatim = [x for x in new if appears_verbatim(text, x)]
    out["EXP05"] = dict_ents + new_verbatim
    # EXP06: dictionary version 2 plus new skills (verbatim check passed) that are not in dictionary 2 and not blocked
    dict2_ents = match(text, gaz2)
    new2 = []
    for x in remove_overlaps(dict2_ents, new_verbatim):
        key_t, key_c = x["text"].strip().lower(), x["canonical"].strip().lower()
        if key_t in blocked or key_c in blocked or key_t in a2c2 or key_c in a2c2:
            continue
        new2.append(dict(x, pending_review=True))
    out["EXP06"] = dict2_ents + new2
    out["EXP06b"] = dict2_ents
    out["EXP07"] = filter_generic_ai(text, add_ai_skills(text, dict2_ents + new2))
    return out


def cmd_build(args):
    docs = load_postings(args.split)
    tax1 = load_base_taxonomy()
    gaz1, a2c1 = icain_utils.build_gazetteer(tax1), taxonomy_aliases(tax1)
    added, blocked = load_review_decisions()
    tax2 = updated_taxonomy(tax1, added)
    gaz2, a2c2 = icain_utils.build_gazetteer(tax2), taxonomy_aliases(tax2)
    qwen, phobert = load_predictions(args.split, "qwen"), load_predictions(args.split, "phobert")
    print(f"{args.split}: {len(docs)} postings | Qwen: {'yes' if qwen else 'MISSING'} | "
          f"PhoBERT: {'yes' if phobert else 'MISSING'} | review: {len(added)} added, {len(blocked)} blocked")
    results = defaultdict(list)
    for d in docs:
        for config, ents in build_configurations(d, gaz1, a2c1, gaz2, a2c2, blocked, qwen, phobert,
                                                  MATCHERS[args.matching]).items():
            results[config].append({"id": d["id"], "entities": ents})
    folder = args.split + ("_checked" if args.matching == "checked" else "")
    for config, rows in sorted(results.items()):
        write_jsonl(rows, data_path("skills", "predictions", folder, f"{config}.jsonl"))
        print(f"  {config}: {sum(len(r['entities']) for r in rows)} skill mentions")
    json.dump(tax2, open(data_path("skills", "skill_dictionary_v2.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


# --------------------------------------------------------------------------- #
# Review list (development set only)
# --------------------------------------------------------------------------- #
def cmd_review_list(args):
    docs = {d["id"]: d for d in load_postings("dev")}
    qwen = load_predictions("dev", "qwen")
    if qwen is None:
        raise SystemExit("skills/predictions/dev/qwen.jsonl is missing (run: run_models.py qwen --split dev).")
    tax1 = load_base_taxonomy()
    gaz1, a2c1 = icain_utils.build_gazetteer(tax1), taxonomy_aliases(tax1)
    counts, categories, surface_forms, examples = Counter(), defaultdict(Counter), defaultdict(Counter), {}
    for did, ents in qwen.items():
        text = docs.get(did, {}).get("text", "")
        if not text:
            continue
        dict_ents = icain_utils.gazetteer_match(text, gaz1)
        seen = set()
        for x in remove_overlaps(dict_ents, [normalize_new(e) for e in icain_utils.repair_offsets(text, [dict(e) for e in ents])
                                             if is_new_skill(e, a2c1)]):
            if not appears_verbatim(text, x):
                continue
            key = x["canonical"].lower()
            categories[key][x["category"]] += 1
            surface_forms[key][x["text"].strip()] += 1
            if key not in seen:
                counts[key] += 1
                seen.add(key)
            if key not in examples and x["start"] >= 0:
                examples[key] = text[max(0, x["start"] - 60):x["end"] + 60].replace("\n", " ")
    previous = {r["name"].strip().lower(): r for r in read_csv(REVIEW_FILE)} if os.path.exists(REVIEW_FILE) else {}
    rows = []
    for key, n in counts.most_common():
        r = previous.get(key, {})
        rows.append({"name": r.get("name") or surface_forms[key].most_common(1)[0][0], "n_postings": n,
                     "category": categories[key].most_common(1)[0][0],
                     "surface_form": "|".join(c for c, _ in surface_forms[key].most_common(5)),
                     "example": examples.get(key, ""), "decision": r.get("decision", ""),
                     "corrected_canonical": r.get("corrected_canonical", ""), "corrected_category": r.get("corrected_category", ""),
                     "note": r.get("note", "")})
    write_csv(rows, REVIEW_FILE)
    print(f"{len(rows)} new skill names -> {REVIEW_FILE}")
    print("Reviewer: fill column decision with 'correct' (add to the dictionary) or 'wrong' (block). "
          "The canonical name (corrected_canonical) and category (corrected_category) can be corrected. "
          "Record the review time.")


# --------------------------------------------------------------------------- #
# Apply the selected configuration to every 2026 IT posting (input of the gap analysis)
# --------------------------------------------------------------------------- #
def cmd_apply(args):
    docs = load_postings("all")
    tax1 = load_base_taxonomy()
    added, blocked = load_review_decisions()
    tax = tax1 if args.config == "EXP01" else updated_taxonomy(tax1, added)
    gaz = icain_utils.build_gazetteer(tax)
    qwen_all = load_predictions("all", "qwen") if args.config in ("EXP06", "EXP07") else None
    a2c = taxonomy_aliases(tax)
    category = {canon: cat for cat, skills in tax.items() for canon in skills}  # one category per skill
    rows = []
    for d in docs:
        text = d["text"]
        ents = MATCHERS[args.matching](text, gaz)
        if qwen_all is not None:  # Qwen was run on every posting: add unreviewed new skills (verbatim check passed)
            new = [normalize_new(x) for x in icain_utils.repair_offsets(text, [dict(x) for x in qwen_all.get(d["id"], [])])
                   if is_new_skill(x, a2c) and appears_verbatim(text, x)]
            ents += [x for x in remove_overlaps(ents, new) if x["canonical"].lower() not in blocked and x["text"].lower() not in blocked]
        if args.config == "EXP07":
            ents = filter_generic_ai(text, add_ai_skills(text, ents))
        for canon, cat in sorted({(x["canonical"], category.get(x["canonical"], x.get("category", "UNK"))) for x in ents}):
            rows.append({"id": d["id"], "source": d.get("source"), "month": d.get("estimated_month"),
                         "seniority": d.get("seniority_std") or d.get("seniority"), "province": d.get("province"),
                         "skill": canon, "category": cat})
    out = data_path("skills", f"posting_skills_{args.config}.csv")
    write_csv(rows, out)
    print(f"{len(docs)} postings, {len(rows)} (posting, skill) pairs -> {out}"
          + ("" if qwen_all is not None or args.config == "EXP01" else
             " | Qwen has not been run on every posting: only the dictionary updated after review is used"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("build", help="write EXP01 to EXP07 predictions for one split")
    a.add_argument("--split", dest="split", choices=["icain", "dev", "test"], required=True)
    a.add_argument("--matching", choices=sorted(MATCHERS), default="icain", help="dictionary matcher")
    sub.add_parser("review-list", help="list new skill names found by Qwen3-8B on the development set")
    b = sub.add_parser("apply", help="extract skills from every 2026 IT posting with one configuration")
    b.add_argument("--config", dest="config", default=MAIN_CONFIG, choices=["EXP01", "EXP06", "EXP07"])
    b.add_argument("--matching", choices=sorted(MATCHERS), default="checked", help="dictionary matcher")
    args = ap.parse_args()
    {"build": cmd_build, "review-list": cmd_review_list, "apply": cmd_apply}[args.cmd](args)


if __name__ == "__main__":
    main()
