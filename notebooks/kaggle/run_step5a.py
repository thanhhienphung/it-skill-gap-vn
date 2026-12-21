"""Kaggle script for step 5a (Qwen3-8B).

It unpacks the project bundle from the attached Kaggle dataset, runs Qwen3-8B on one split and saves the
predictions in /kaggle/working/predictions/<split>/, which Kaggle keeps as the notebook output.
See docs/run_on_kaggle.md.
"""
import glob
import os
import shutil
import subprocess
import sys
import zipfile

SPLIT = "test"     # "test" (100 postings) or "dev" (1,486 postings)
MAX_HOURS = 11.5   # stop before the 12-hour Kaggle limit, so the output is saved

work = "/kaggle/working/repo"
bundles = glob.glob("/kaggle/input/**/bundle.zip", recursive=True)
if bundles:
    zipfile.ZipFile(bundles[0]).extractall(work)
else:  # Kaggle may have unpacked the archive already
    src = os.path.dirname(glob.glob("/kaggle/input/**/requirements-gpu.txt", recursive=True)[0])
    shutil.copytree(src, work, dirs_exist_ok=True)
os.chdir(work)
os.environ["CUDA_VISIBLE_DEVICES"] = "0"  # one GPU: a 4-bit model split over two T4 cards is slower
os.environ["PYTHONUNBUFFERED"] = "1"


def run(args, timeout=None):
    print("$", " ".join(args), flush=True)
    try:
        return subprocess.run(args, timeout=timeout).returncode
    except subprocess.TimeoutExpired:
        print(f"Stopped after {MAX_HOURS} hours. Finished postings are saved.", flush=True)
        return 0


run([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements-gpu.txt"])
run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv"])
run([sys.executable, "src/models/run_models.py", "check", "--model", "qwen"])
run([sys.executable, "src/models/run_models.py", "qwen", "--split", SPLIT], timeout=int(MAX_HOURS * 3600))
run([sys.executable, "src/models/run_models.py", "check", "--model", "qwen"])

out = "/kaggle/working/predictions"
shutil.copytree(os.path.join(work, "data", "job_postings_2026", "skills", "predictions", SPLIT),
                os.path.join(out, SPLIT), dirs_exist_ok=True)
shutil.rmtree(work)  # keep only the predictions in the notebook output
print("Output:", os.listdir(os.path.join(out, SPLIT)))
