"""Add Qwen predictions from a Kaggle run to the local prediction folder, matched by posting id.

Usage: python notebooks/kaggle/merge_predictions.py <downloaded folder> <local folder>
Example: python notebooks/kaggle/merge_predictions.py kaggle_output/predictions/dev data/job_postings_2026/skills/predictions/dev

Local records are kept. Records with a new id are added. The local files are copied to *.bak_<time> first.
"""
import json
import os
import shutil
import sys
import time

new_dir, local_dir = sys.argv[1], sys.argv[2]
os.makedirs(local_dir, exist_ok=True)
stamp = time.strftime("%Y%m%d_%H%M%S")
for name in ("qwen.jsonl", "qwen_raw.jsonl"):
    new_path, local_path = os.path.join(new_dir, name), os.path.join(local_dir, name)
    if not os.path.exists(new_path):
        print(f"skip {name}: not in {new_dir}")
        continue
    old = []
    if os.path.exists(local_path):
        shutil.copy2(local_path, f"{local_path}.bak_{stamp}")
        with open(local_path, encoding="utf-8") as fh:
            old = [json.loads(line) for line in fh if line.strip()]
    seen = {r["id"] for r in old}
    with open(new_path, encoding="utf-8") as fh:
        added = [r for r in (json.loads(line) for line in fh if line.strip()) if r["id"] not in seen]
    with open(local_path, "w", encoding="utf-8", newline="\n") as fh:
        for r in old + added:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{name}: {len(old)} kept + {len(added)} added = {len(old) + len(added)}")
new_meta = os.path.join(new_dir, "qwen_meta.json")
if os.path.exists(new_meta) and not os.path.exists(os.path.join(local_dir, "qwen_meta.json")):
    shutil.copy2(new_meta, local_dir)
