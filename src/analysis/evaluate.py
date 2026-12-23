# -*- coding: utf-8 -*-
"""Gold labels, inter-annotator agreement and scoring of EXP01 to EXP07 (thesis section 3.5).

Usage (from the repository root):
  python src/analysis/evaluate.py gold --annotator1 a.json --annotator2 b.json
        Convert two Label Studio JSON exports into labels, measure agreement and list disagreements
        Output: skills/gold/annotator1.jsonl, annotator2.jsonl, agreement.json, disagreements.csv
  python src/analysis/evaluate.py gold --final c.json
        Label Studio export after disagreements are resolved. Output: skills/gold/gold_2026.jsonl
  python src/analysis/evaluate.py score --split test [--bootstrap 1000]
        Score every configuration in skills/predictions/<split>/. Output: results/scores_<split>.csv and .md
        (split icain uses the 286 gold postings of the ICAIN paper)
"""
import argparse
import json
import os
import random
from collections import Counter

import sys  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # src/ for common, icain_utils
from common import (DATA_DIR, ICAIN_DIR, CATEGORIES, CATEGORY_LABELS, icain_utils, read_jsonl, write_csv, write_jsonl,
                    data_path, taxonomy_aliases, load_base_taxonomy)

CONFIG_ORDER = ["EXP01", "EXP02", "EXP03", "EXP04", "EXP05", "EXP06", "EXP06b", "EXP07"]
COMPARED_PAIRS = [("EXP04", "EXP01"), ("EXP05", "EXP04"), ("EXP06", "EXP05"), ("EXP07", "EXP06"), ("EXP07", "EXP01")]


# --------------------------------------------------------------------------- #
# Gold labels and agreement
# --------------------------------------------------------------------------- #
def from_label_studio(path):
    a2c, c2c = icain_utils.build_normalization_map(load_base_taxonomy())
    return icain_utils.labelstudio_to_gold(json.load(open(path, encoding="utf-8")), a2c, c2c)


def agreement(g1, g2):
    """Agreement = F1 with annotator 1 as gold and annotator 2 as prediction (common practice for entity labelling)."""
    m1, m2 = icain_utils.docs_to_id_map(g1), icain_utils.docs_to_id_map(g2)
    common_ids = set(m1) & set(m2)
    m1, m2 = {k: m1[k] for k in common_ids}, {k: m2[k] for k in common_ids}
    r = icain_utils.evaluate(m1, m2)
    return {"n_common_postings": len(common_ids), "match_span_and_category": icain_utils._score_counter(
        m1, m2, lambda e: (e["start"], e["end"], e.get("category")))["f1"],
            "match_span": r["exact_span"]["f1"], "match_canonical": r["normalized"]["f1"],
            "per_category": {CATEGORY_LABELS.get(k, k): v["f1"] for k, v in r["per_category"].items()}}


def disagreements(g1, g2):
    m2 = {d["id"]: d for d in g2}
    rows = []
    for d in g1:
        if d["id"] not in m2:
            continue
        a = {(e["start"], e["end"], e["category"]): e["text"] for e in d["entities"]}
        b = {(e["start"], e["end"], e["category"]): e["text"] for e in m2[d["id"]]["entities"]}
        for k in sorted(set(a) ^ set(b)):
            rows.append({"id": d["id"], "span": f"{k[0]}-{k[1]}", "text": a.get(k) or b.get(k), "category": k[2],
                         "annotator1": "yes" if k in a else "", "annotator2": "yes" if k in b else "",
                         "context": d["text"][max(0, k[0] - 50):k[1] + 50].replace("\n", " ")})
    return rows


def cmd_gold(args):
    if args.final:
        g = from_label_studio(args.final)
        write_jsonl(g, data_path("skills", "gold", "gold_2026.jsonl"))
        print(f"Final gold labels: {len(g)} postings, {sum(len(d['entities']) for d in g)} skill mentions")
        return
    g1, g2 = from_label_studio(args.annotator1), from_label_studio(args.annotator2)
    write_jsonl(g1, data_path("skills", "gold", "annotator1.jsonl"))
    write_jsonl(g2, data_path("skills", "gold", "annotator2.jsonl"))
    agr = agreement(g1, g2)
    json.dump(agr, open(data_path("skills", "gold", "agreement.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    rows = disagreements(g1, g2)
    write_csv(rows, data_path("skills", "gold", "disagreements.csv"))
    print(json.dumps(agr, ensure_ascii=False, indent=1))
    print(f"{len(rows)} spans marked differently by the two annotators -> skills/gold/disagreements.csv")


# --------------------------------------------------------------------------- #
# Scores with confidence intervals (bootstrap, section 3.5.2)
# --------------------------------------------------------------------------- #
def score(gold, pred, ids, seen=None):
    g = {i: gold.get(i, []) for i in ids}
    pr = {i: pred.get(i, []) for i in ids}
    return icain_utils.evaluate(g, pr, seen_canon=seen)


def count_hallucinated(pred, text_by_id):
    """Number of predicted skills whose text does not appear in the posting."""
    n = 0
    for i, ents in pred.items():
        t = text_by_id.get(i, "").lower()
        n += sum(1 for e in ents if (e.get("text") or "").strip() and (e.get("text") or "").strip().lower() not in t)
    return n


def cmd_score(args):
    if args.split == "icain":
        gold_docs = read_jsonl(os.path.join(ICAIN_DIR, "gold", "test_gold.jsonl"))
    else:
        if args.provisional:  # suggested labels: converted from the Label Studio file with predictions by the same function as the real gold
            ls = json.load(open(data_path("evaluation", "label_studio_tasks_with_suggestions.json"), encoding="utf-8"))
            ls = [{"data": t["data"], "annotations": t["predictions"]} for t in ls]
            a2c, c2c = icain_utils.build_normalization_map(load_base_taxonomy())
            gold_docs = icain_utils.labelstudio_to_gold(ls, a2c, c2c)
        else:
            gold_docs = read_jsonl(data_path("skills", "gold", "gold_2026.jsonl"))
    gold = icain_utils.docs_to_id_map(gold_docs)
    text_by_id = {d["id"]: d["text"] for d in gold_docs}
    ids = sorted(gold)
    seen = set(taxonomy_aliases(load_base_taxonomy()))  # skills "in the base dictionary"
    checked = "_checked" if args.matching == "checked" else ""
    pred_dir = data_path("skills", "predictions", args.split + checked, "x")[:-1]
    configs = [c for c in CONFIG_ORDER if os.path.exists(os.path.join(pred_dir, f"{c}.jsonl"))]
    pred = {c: {d["id"]: d["entities"] for d in read_jsonl(os.path.join(pred_dir, f"{c}.jsonl"))} for c in configs}

    rng = random.Random(2026)
    samples = [[rng.choice(ids) for _ in ids] for _ in range(args.bootstrap)]

    def boot(c):
        vals = {"p": [], "r": [], "micro": [], "macro": []}
        for s in samples:
            g = {f"{k}#{j}": gold[i] for j, i in enumerate(s) for k in [0]}
            q = {f"{k}#{j}": pred[c].get(i, []) for j, i in enumerate(s) for k in [0]}
            r = icain_utils.evaluate(g, q)
            vals["p"].append(r["normalized"]["precision"]); vals["r"].append(r["normalized"]["recall"])
            vals["micro"].append(r["micro_f1"]); vals["macro"].append(r["macro_f1"])
        return vals

    def ci(v):
        v = sorted(v)
        return v[int(0.025 * len(v))], v[int(0.975 * len(v)) - 1]

    rows, boots = [], {}
    for c in configs:
        r = score(gold, pred[c], ids, seen)
        boots[c] = boot(c)
        row = {"config": c, "n_postings": len(ids),
               "precision": r["normalized"]["precision"], "recall": r["normalized"]["recall"],
               "micro_f1": r["micro_f1"], "macro_f1": r["macro_f1"],
               "micro_f1_ci95": "%.3f-%.3f" % ci(boots[c]["micro"]),
               "macro_f1_ci95": "%.3f-%.3f" % ci(boots[c]["macro"]),
               "recall_out_of_dictionary": r.get("unseen", {}).get("recall"),
               "n_new_skills_found": r.get("unseen", {}).get("tp"),
               "n_new_skills_in_gold": (r.get("unseen", {}).get("tp", 0) + r.get("unseen", {}).get("fn", 0)),
               "n_hallucinated_skills": count_hallucinated({i: pred[c].get(i, []) for i in ids}, text_by_id),
               "n_pending_names": sum(1 for i in ids for e in pred[c].get(i, []) if e.get("pending_review"))}
        for k in CATEGORIES:
            row[f"f1_{k}"] = r["per_category"].get(k, {}).get("f1")
        rows.append(row)
    # Compare each pair of configurations on the SAME bootstrap samples (section 3.5.2)
    comparisons = []
    for a, b in COMPARED_PAIRS:
        if a in boots and b in boots:
            for metric in ("micro", "macro", "p"):
                d = [x - y for x, y in zip(boots[a][metric], boots[b][metric])]
                lo, hi = ci(d)
                comparisons.append({"comparison": f"{a} - {b}",
                                    "metric": {"micro": "Micro-F1", "macro": "Macro-F1", "p": "Precision"}[metric],
                                    "mean_difference": round(sum(d) / len(d), 4), "ci95": f"{lo:.3f}-{hi:.3f}",
                                    "conclusion": "clear difference" if lo > 0 or hi < 0 else "no clear difference"})
    suffix = checked + ("_provisional" if args.provisional else "")
    write_csv(rows, data_path("results", f"scores_{args.split}{suffix}.csv"))
    write_csv(comparisons, data_path("results", f"config_comparison_{args.split}{suffix}.csv"))
    L = [f"# Scores: split {args.split} ({len(ids)} postings, {args.bootstrap} bootstrap samples)", ""] + (
        ["> **PROVISIONAL**: the gold labels are unreviewed suggested labels (suggested.jsonl). "
         "Do not report these numbers.", ""] if args.provisional else []) + [
         "| Config | P | R | Micro-F1 (95% CI) | Macro-F1 (95% CI) | F1 AI/data | New skills found | Hallucinated skills |",
         "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['config']} | {r['precision']:.3f} | {r['recall']:.3f} | {r['micro_f1']:.3f} ({r['micro_f1_ci95']}) | "
                 f"{r['macro_f1']:.3f} ({r['macro_f1_ci95']}) | {r['f1_ai_data_technology'] if r['f1_ai_data_technology'] is not None else '-'} | "
                 f"{r['n_new_skills_found']}/{r['n_new_skills_in_gold']} | {r['n_hallucinated_skills']} |")
    L += ["", "| Comparison | Metric | Difference | 95% CI | Conclusion |", "|---|---|---|---|---|"]
    L += [f"| {s['comparison']} | {s['metric']} | {s['mean_difference']:+.3f} | {s['ci95']} | {s['conclusion']} |" for s in comparisons]
    open(data_path("results", f"scores_{args.split}{suffix}.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("gold", help="build gold labels from Label Studio exports and measure agreement")
    a.add_argument("--annotator1", help="Label Studio JSON export of annotator 1")
    a.add_argument("--annotator2", help="Label Studio JSON export of annotator 2")
    a.add_argument("--final", help="Label Studio JSON export after disagreements are resolved")
    b = sub.add_parser("score", help="score every configuration found in skills/predictions/<split>/")
    b.add_argument("--split", choices=["icain", "test"], required=True)
    b.add_argument("--matching", choices=["icain", "checked"], default="icain",
                   help="dictionary matcher used by extract_skills.py build (checked: files with the _checked suffix)")
    b.add_argument("--bootstrap", type=int, default=1000, help="number of bootstrap samples")
    b.add_argument("--provisional", action="store_true",
                   help="score against unreviewed suggested labels (output files get the _provisional suffix)")
    args = ap.parse_args()
    {"gold": cmd_gold, "score": cmd_score}[args.cmd](args)


if __name__ == "__main__":
    main()
