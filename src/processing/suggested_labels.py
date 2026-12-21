# -*- coding: utf-8 -*-
"""Turn SUGGESTED labels (written per posting with the ICAIN annotation guideline) into a Label Studio file with
pre-filled suggestions, to be reviewed and corrected in Label Studio. An optional second annotator labels the raw
text without this file.

Input : evaluation/suggestions/*.json   each file: {"<posting id>": [["<verbatim span>", "<group>"], ...], ...}
Output: evaluation/label_studio_tasks_with_suggestions.json   (import into Label Studio, shown under Predictions)
        skills/gold/suggested.jsonl                           (trace, to compare suggestions with corrected labels)
        evaluation/suggestions/suggestion_report.md           (spans not found verbatim, unknown groups)

Every occurrence of a span in a posting is one entity (section 4 of the ICAIN guideline).
Usage: python src/processing/suggested_labels.py
"""
import glob
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.environ.get("KLTN_DATA") or os.path.join(ROOT, "data", "job_postings_2026")
CATEGORIES = ["programming_language", "framework_library", "database", "cloud_devops", "tool_platform", "ai_data_technology"]


def find_spans(text, phrase):
    """Every position of a phrase that is not glued to a neighbouring letter or digit (avoids 'Java' in 'JavaScript')."""
    pattern = r"(?<![\w])" + re.escape(phrase) + r"(?![\w+#])"
    return [(m.start(), m.end()) for m in re.finditer(pattern, text)]


def icain_categories():
    """Majority category of each phrase in the ICAIN gold labels (train/val/test), so that suggestions follow the paper's convention."""
    from collections import Counter, defaultdict
    counts = defaultdict(Counter)
    for f in ("train_gold.jsonl", "val_gold.jsonl", "test_gold.jsonl"):
        for line in open(os.path.join(ROOT, "data", "icain", "gold", f), encoding="utf-8"):
            for e in json.loads(line).get("entities", []):
                counts[e["text"].strip().lower()][e["category"]] += 1
    return {k: c.most_common(1)[0][0] for k, c in counts.items()}


def main():
    tasks = json.load(open(os.path.join(DATA_DIR, "evaluation", "label_studio_tasks.json"), encoding="utf-8"))
    suggestions = {}
    suggestions_dir = os.path.join(DATA_DIR, "evaluation", "suggestions")
    # Prefer the second-pass reviewed files (review_batch_k.json) when they exist
    files = (sorted(glob.glob(os.path.join(suggestions_dir, "review_batch_*.json")))
             or sorted(glob.glob(os.path.join(suggestions_dir, "batch_*.json"))))
    print("Using:", ", ".join(os.path.basename(x) for x in files))
    for f in files:
        suggestions.update(json.load(open(f, encoding="utf-8")))
    problems, out_ls, out_gold, n_spans = [], [], [], 0
    convention, recategorized = icain_categories(), []
    rules_path = os.path.join(suggestions_dir, "review_rules.json")
    drop = set(x.lower() for x in json.load(open(rules_path, encoding="utf-8"))["drop"]) if os.path.exists(rules_path) else set()
    dropped = []
    rule_categories = json.load(open(rules_path, encoding="utf-8")).get("recategorize", {}) if os.path.exists(rules_path) else {}
    convention.update(rule_categories)
    missing = [t["data"]["id"] for t in tasks if t["data"]["id"] not in suggestions]
    for t in tasks:
        text, did = t["data"]["text"], t["data"]["id"]
        res, ents, taken = [], [], set()
        for phrase, category in suggestions.get(did, []):
            if phrase.lower() in drop:
                dropped.append(f"{did}: '{phrase}'")
                continue
            if convention.get(phrase.lower(), category) != category:
                recategorized.append(f"{did}: '{phrase}' {category} to {convention[phrase.lower()]}")
                category = convention[phrase.lower()]
            if category not in CATEGORIES:
                problems.append(f"{did}: invalid category '{category}' for '{phrase}'")
                continue
            spans = find_spans(text, phrase)
            if not spans:
                problems.append(f"{did}: '{phrase}' not found verbatim")
            for s, e in spans:
                if any(s < e2 and s2 < e for s2, e2 in taken):  # overlaps a longer span already taken
                    continue
                taken.add((s, e))
                res.append({"from_name": "label", "to_name": "text", "type": "labels",
                            "value": {"start": s, "end": e, "text": text[s:e], "labels": [category]}})
                ents.append({"start": s, "end": e, "text": text[s:e], "category": category})
        n_spans += len(res)
        out_ls.append({"data": t["data"], "predictions": [{"model_version": "suggestion", "result": res}]})
        out_gold.append({"id": did, "entities": sorted(ents, key=lambda x: x["start"])})
    json.dump(out_ls, open(os.path.join(DATA_DIR, "evaluation", "label_studio_tasks_with_suggestions.json"), "w",
                           encoding="utf-8"), ensure_ascii=False, indent=1)
    os.makedirs(os.path.join(DATA_DIR, "skills", "gold"), exist_ok=True)
    with open(os.path.join(DATA_DIR, "skills", "gold", "suggested.jsonl"), "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in out_gold)
    L = ["# Suggested labels report", "",
         f"- Postings in the test set: {len(tasks)}. With suggestions: {len(tasks) - len(missing)}",
         f"- Suggested spans: {n_spans}", f"- Postings without suggestions: {', '.join(missing) or 'none'}", "",
         "## Phrases to check", ""] + [f"- {x}" for x in problems] + [
         "", "## Categories changed to match the ICAIN gold convention", ""] + [f"- {x}" for x in recategorized] + [
         "", f"## Phrases dropped by review_rules.json ({len(dropped)})", ""] + [f"- {x}" for x in dropped]
    open(os.path.join(DATA_DIR, "evaluation", "suggestions", "suggestion_report.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L[:6]), f"\n{len(problems)} phrases to check, {len(recategorized)} category changes from ICAIN")


if __name__ == "__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    main()
