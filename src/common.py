# -*- coding: utf-8 -*-
"""Shared paths, I/O helpers and dataset loaders used across the pipeline.

Directory layout (relative to the repository root):

    configs/                       taxonomy, normalization map, simulation parameters
    data/job_postings_2026/        job-posting data (override with the KLTN_DATA environment variable)
    data/github_innovation_graph/  GitHub Innovation Graph exports (skill supply)
    data/icain/                    ICAIN benchmark files: gold/, predictions/, it_subset.jsonl
    src/                           source code, including the vendored icain_utils.py
"""
import csv
import json
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import icain_utils  # noqa: E402  (taxonomy matching, BIO encoding and evaluation from the ICAIN benchmark)

CONFIG_DIR = os.path.join(REPO_ROOT, "configs")
DATA_DIR = os.environ.get("KLTN_DATA") or os.path.join(REPO_ROOT, "data", "job_postings_2026")
GITHUB_DIR = os.path.join(REPO_ROOT, "data", "github_innovation_graph")

# Skill extraction configuration used for the gap analysis, the recommendations and Power BI.
# EXP06 is chosen from the test set scores (results/scores_test.md).
MAIN_CONFIG = "EXP06"
ICAIN_DIR = os.path.join(REPO_ROOT, "data", "icain")

CATEGORIES = icain_utils.CFG["CATEGORIES"]
CATEGORY_LABELS = {
    "programming_language": "Programming language",
    "framework_library": "Framework/library",
    "database": "Database",
    "cloud_devops": "Cloud/DevOps",
    "tool_platform": "Tool/platform",
    "ai_data_technology": "AI/data",
}

# Dataset splits: name -> path relative to DATA_DIR.
SPLIT_FILES = {
    "dev": ("evaluation", "dev_2026.jsonl"),              # development set (January to August 2026)
    "test": ("evaluation", "test_2026.jsonl"),            # locked test set (September to December 2026)
    "all": ("processed", "it_postings_2026.jsonl"),       # every cleaned IT posting of 2026
}


def data_path(*parts):
    """Return a path inside DATA_DIR and create its parent directory."""
    path = os.path.join(DATA_DIR, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def read_jsonl(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def write_jsonl(rows, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def read_csv(path):
    with open(path, encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def write_csv(rows, path, columns=None):
    """Write UTF-8 CSV with BOM so that Excel and Power BI read accented text correctly."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows = list(rows)
    columns = columns or (list(rows[0].keys()) if rows else [])
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def load_base_taxonomy():
    """The 202-skill base taxonomy of the ICAIN benchmark (configuration EXP01)."""
    with open(os.path.join(CONFIG_DIR, "skills_taxonomy.json"), encoding="utf-8") as fh:
        return json.load(fh)


def load_alias_map():
    """Alias (lower case) -> canonical skill name, from configs/normalization_map.json."""
    with open(os.path.join(CONFIG_DIR, "normalization_map.json"), encoding="utf-8") as fh:
        return json.load(fh)["alias2canon"]


def taxonomy_aliases(taxonomy):
    """Every canonical name and alias (lower case) contained in a taxonomy."""
    alias_to_canonical, _ = icain_utils.build_normalization_map(taxonomy)
    return alias_to_canonical


def load_split(split):
    """Load a dataset split as a list of dicts with at least "id" and "text".

    "icain" returns the 286-posting ICAIN test set. Other splits join title and body exactly as the
    text shown to annotators in Label Studio: title + newline + body.
    """
    if split == "icain":
        gold = read_jsonl(os.path.join(ICAIN_DIR, "gold", "test_gold.jsonl"))
        return [{"id": d["id"], "text": d["text"]} for d in gold]
    docs = read_jsonl(os.path.join(DATA_DIR, *SPLIT_FILES[split]))
    for d in docs:
        d["text"] = f"{d.get('title') or ''}\n{d.get('body_text') or ''}"
    return docs
