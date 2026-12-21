"""Build the private Kaggle dataset for step 5a.

Usage: python notebooks/kaggle/build_bundle.py <output folder> [<kaggle username>]
Run it from the repository root. The output folder gets bundle.zip and dataset-metadata.json.

The bundle holds the code, the configuration, the ICAIN labels, the development and test sets and any Qwen
predictions that already exist (so a new run skips them). It holds no model weights, no gold labels of the
test set and no raw data.
"""
import json
import os
import sys
import zipfile

out = sys.argv[1]
user = sys.argv[2] if len(sys.argv) > 2 else "<username>"
data = os.path.join("data", "job_postings_2026")
include_dirs = ["src", "configs", os.path.join("data", "icain")]
include_files = [
    "requirements-gpu.txt",
    os.path.join(data, "evaluation", "dev_2026.jsonl"),
    os.path.join(data, "evaluation", "test_2026.jsonl"),
    os.path.join(data, "evaluation", "test_set_lock.txt"),
]
for split in ("dev", "test"):
    for name in ("qwen.jsonl", "qwen_raw.jsonl", "qwen_meta.json"):
        path = os.path.join(data, "skills", "predictions", split, name)
        if os.path.exists(path):
            include_files.append(path)

os.makedirs(out, exist_ok=True)
count = 0
with zipfile.ZipFile(os.path.join(out, "bundle.zip"), "w", zipfile.ZIP_DEFLATED) as z:
    for d in include_dirs:
        for root, _, files in os.walk(d):
            if "__pycache__" in root:
                continue
            for name in files:
                full = os.path.join(root, name)
                z.write(full, full.replace(os.sep, "/"))
                count += 1
    for rel in include_files:
        z.write(rel, rel.replace(os.sep, "/"))
        count += 1
meta = {"title": "KLTN skill gap bundle", "id": f"{user}/kltn-skill-gap-bundle", "licenses": [{"name": "other"}]}
with open(os.path.join(out, "dataset-metadata.json"), "w", encoding="utf-8") as fh:
    json.dump(meta, fh, indent=2)
print(f"{count} files written to {os.path.join(out, 'bundle.zip')}")
