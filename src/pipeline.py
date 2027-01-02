# -*- coding: utf-8 -*-
"""Pipeline runner: from raw job postings to the Power BI dashboard, one step at a time.

  python src/pipeline.py                       show the status of every step
  python src/pipeline.py run <step>            run one automatic step, for example: run clean
  python src/pipeline.py run auto              run every automatic step that is ready, stop at a manual step
  python src/pipeline.py run lock_test_set --confirm
                                               select and lock the test set (once, after quality_check passes)

Set KLTN_DATA=<folder> to run the whole pipeline on a copy of the data.
"""
import argparse
import csv
import glob
import json
import os
import shutil
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
CODE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(CODE)
DATA_DIR = os.environ.get("KLTN_DATA") or os.path.join(ROOT, "data", "job_postings_2026")
PY = sys.executable
sys.path.insert(0, CODE)
from common import MAIN_CONFIG  # noqa: E402

MAIN_SKILLS_FILE = f"posting_skills_{MAIN_CONFIG}.csv"


def f(*parts):
    return os.path.join(DATA_DIR, *parts)


def exists(*parts):
    return os.path.exists(f(*parts))


def count_lines(path):
    try:
        with open(path, encoding="utf-8-sig") as fh:
            return sum(1 for line in fh if line.strip())
    except OSError:
        return 0


def review_done():
    path = f("skills", "review", "review_list.csv")
    if not os.path.exists(path):
        return False
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    return bool(rows) and all((r.get("decision") or "").strip() in ("correct", "wrong") for r in rows)


def qwen_done():
    """Step 5a is done when every posting of the test set and of the development set has a Qwen prediction."""
    return all(count_lines(f("skills", "predictions", split, "qwen.jsonl")) >= count_lines(f("evaluation", name)) > 0
               for split, name in (("test", "test_2026.jsonl"), ("dev", "dev_2026.jsonl")))


QUALITY_PASS_LINE = "Test set lock verdict: PASSED"


def quality_passed():
    path = f("processed", "quality_report.md")
    return os.path.exists(path) and QUALITY_PASS_LINE in open(path, encoding="utf-8").read()


# Each step: code, title, kind (auto / manual / lock), commands, ready (inputs present),
# done (output present) and a hint for manual steps.
STEPS = [
    dict(code="collect", title="1. Collect job postings", kind="manual",
         commands=[[PY, "collection/crawl.py", "export"]],
         done=lambda: bool(glob.glob(f("raw", "*.jsonl"))),
         hint="Collection runs in the background (crawl.py run, jobspy_collect.py). "
              "Progress: python src/collection/crawl.py status"),
    dict(code="clean", title="2. Merge, clean, keep 2026 IT postings, group duplicates", kind="auto",
         commands=[[PY, "processing/merge_clean.py"]], ready=lambda: bool(glob.glob(f("raw", "*.jsonl"))),
         done=lambda: exists("processed", "it_postings_2026.jsonl")),
    dict(code="quality_check", title="3. Quality check (gate before the test set is locked)", kind="auto",
         commands=[[PY, "processing/quality_check.py"]], ready=lambda: exists("processed", "it_postings_2026.jsonl"),
         done=quality_passed, allow_failure=True,
         hint="If the check fails, collect more postings (usually TopCV and CareerViet) and run again from step 2."),
    dict(code="lock_test_set", title="4. Select and lock the test set of about 100 postings (once)", kind="lock",
         commands=[[PY, "processing/split_dataset.py"]], ready=quality_passed,
         done=lambda: exists("evaluation", "test_set_lock.txt"),
         hint="Run: python src/pipeline.py run lock_test_set --confirm (after step 3 passes)."),
    dict(code="qwen", title="5a. Qwen3-8B zero-shot skill extraction (GPU)", kind="manual",
         ready=lambda: exists("evaluation", "test_set_lock.txt"),
         done=qwen_done,
         hint="Run notebooks/step5a_qwen3_colab.ipynb on a T4 GPU, then copy skills/predictions/ back "
              "(see docs/models.md)."),
    dict(code="phobert", title="5b. PhoBERT fine-tuning and prediction (GPU recommended)", kind="manual",
         ready=lambda: exists("evaluation", "test_set_lock.txt"),
         done=lambda: exists("skills", "predictions", "test", "phobert.jsonl"),
         hint="Run notebooks/step5b_phobert_colab.ipynb, or python src/models/run_models.py phobert and "
              "phobert-sliding (see docs/models.md)."),
    dict(code="annotate", title="6. Review the test set labels and build the gold labels", kind="manual",
         ready=lambda: exists("evaluation", "label_studio_tasks.json"),
         done=lambda: exists("skills", "gold", "gold_2026.jsonl"),
         hint="Run python src/processing/suggested_labels.py, review every suggested label in Label Studio "
              "(configs/labelstudio_config.xml), export JSON, then python src/analysis/evaluate.py gold --final final.json "
              "(see docs/analysis.md, step 6)"),
    dict(code="review_list", title="7a. List new skill names for review", kind="auto",
         commands=[[PY, "analysis/extract_skills.py", "review-list"]],
         ready=lambda: exists("skills", "predictions", "dev", "qwen.jsonl"),
         done=lambda: exists("skills", "review", "review_list.csv")),
    dict(code="review", title="7b. Mark each new skill name as correct or wrong", kind="manual",
         ready=lambda: exists("skills", "review", "review_list.csv"), done=review_done,
         hint="Open skills/review/review_list.csv and set column decision to correct or wrong on every row."),
    dict(code="evaluate", title="8. Score EXP01 to EXP07 on the test set", kind="auto",
         commands=[[PY, "analysis/extract_skills.py", "build", "--split", "test"],
                   [PY, "analysis/evaluate.py", "score", "--split", "test"],
                   [PY, "analysis/extract_skills.py", "build", "--split", "test", "--matching", "checked"],
                   [PY, "analysis/evaluate.py", "score", "--split", "test", "--matching", "checked"]],
         ready=lambda: exists("skills", "gold", "gold_2026.jsonl") and exists("skills", "predictions", "test", "qwen.jsonl")
         and review_done(),
         done=lambda: exists("results", "scores_test.md")),
    dict(code="extract_all", title=f"9. Extract skills from every posting ({MAIN_CONFIG}, and EXP01 for comparison)", kind="auto",
         commands=[[PY, "analysis/extract_skills.py", "apply", "--config", MAIN_CONFIG],
                   [PY, "analysis/extract_skills.py", "apply", "--config", "EXP01"]],
         ready=lambda: exists("processed", "it_postings_2026.jsonl"),
         done=lambda: exists("skills", MAIN_SKILLS_FILE),
         hint="Best run after step 7b so that the updated dictionary is used."),
    dict(code="skill_gap", title="10. Supply and demand gap, trends, same-period comparison, sensitivity", kind="auto",
         commands=[[PY, "analysis/skill_gap.py"]], ready=lambda: exists("skills", MAIN_SKILLS_FILE),
         done=lambda: exists("results", "skill_gap.csv")),
    dict(code="recommend", title="11. Training or hiring recommendations for the simulated company", kind="auto",
         commands=[[PY, "analysis/recommend.py"]], ready=lambda: exists("results", "skill_gap.csv"),
         done=lambda: exists("results", "pbi_recommendations.csv")),
    dict(code="power_bi", title="12. Power BI tables and data dictionary", kind="auto",
         commands="export_power_bi", ready=lambda: exists("results", "pbi_recommendations.csv"),
         done=lambda: exists("results", "power_bi", "data_dictionary.md")),
    dict(code="dashboard", title="13. Power BI dashboard (project file)", kind="auto",
         commands=[[PY, "dashboard/build_dashboard.py"]],
         ready=lambda: exists("results", "power_bi", "data_dictionary.md"),
         done=lambda: exists("dashboard", "skill_gap_dashboard.pbip")),
]
STEP_BY_CODE = {s["code"]: s for s in STEPS}

# --------------------------------------------------------------------------- #
# Step 12: Power BI tables
# --------------------------------------------------------------------------- #
TABLE_DESCRIPTIONS = {
    "postings.csv": "One row per 2026 IT posting (without the posting text): source, month, seniority, province, company.",
    MAIN_SKILLS_FILE: f"One row per (posting, skill) pair from the main configuration {MAIN_CONFIG}. Joins to postings on column id.",
    "demand.csv": "Demand for each skill: number and share of postings that mention it.",
    "demand_by_source.csv": "Demand for each skill, split by source.",
    "demand_by_level.csv": "Number of postings that mention each skill, by standardised seniority.",
    "supply_github.csv": "Supply: share of GitHub accounts in Vietnam by language or topic (GitHub Innovation Graph).",
    "skill_gap.csv": "Supply and demand gap index of each skill for every variant (column variant, 'main' is the main run).",
    "gap_sensitivity.csv": "Sensitivity of the 'tight' label to the method, threshold and data source.",
    "monthly_trends.csv": "Share of postings that mention each skill, by month.",
    "trends.csv": "Rising and falling skills (second half against first half of 2026), with confidence intervals.",
    "same_period_comparison.csv": "Skill shares in 2025 (VietJobs) against TopCV from July to October 2026.",
    "pbi_recommendations.csv": "Recommendations for the simulated company in 3 scenarios: train, hire or sufficient staff, priority score, explanation.",
    "pbi_employee_skills.csv": "Skills and proficiency level of each simulated employee.",
    "pbi_project_demand.csv": "Skill needs of upcoming projects, by scenario.",
    "pbi_reskilling.csv": "Reskilling proposals for surplus staff.",
    "pbi_recommendation_sensitivity.csv": "Whether recommendations change when cost, time and weight assumptions change.",
    "market_data_value.csv": "Recommendations with and without market data. Skills without supply data differ only because they get a two-case answer.",
    "scores_test.csv": "Scores of EXP01 to EXP07 on the 2026 test set.",
}


def export_power_bi():
    out = f("results", "power_bi")
    os.makedirs(out, exist_ok=True)
    postings = [json.loads(l) for l in open(f("processed", "it_postings_2026.jsonl"), encoding="utf-8")]
    columns = ["id", "source", "estimated_month", "seniority_std", "province", "company", "title", "url"]
    with open(os.path.join(out, "postings.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "source", "month", "seniority", "province", "company", "title", "url"])
        for t in postings:
            w.writerow([t.get(c) for c in columns])
    sources = {MAIN_SKILLS_FILE: f("skills", MAIN_SKILLS_FILE)}
    sources.update({name: f("results", name) for name in TABLE_DESCRIPTIONS
                    if name not in ("postings.csv", MAIN_SKILLS_FILE)})
    L = ["# Power BI data dictionary", "",
         "Open Power BI Desktop, select Get data > Text/CSV and load each file in this folder (UTF-8 encoding).",
         f"Main relationship: postings[id] 1-n {MAIN_SKILLS_FILE[:-4]}[id]. Skill tables join on column skill.", ""]
    for name, description in TABLE_DESCRIPTIONS.items():
        src = os.path.join(out, name) if name == "postings.csv" else sources.get(name)
        if not src or not os.path.exists(src):
            L.append(f"- **{name}**: not available yet (the step that writes this file has not run).")
            continue
        if name != "postings.csv":
            shutil.copy(src, os.path.join(out, name))
        with open(src, encoding="utf-8-sig") as fh:
            header = next(csv.reader(fh), [])
        L.append(f"- **{name}** ({count_lines(src) - 1} rows): {description}  \n  Columns: {', '.join(header)}")
    open(os.path.join(out, "data_dictionary.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


# --------------------------------------------------------------------------- #
def show_status():
    print(f"Data: {DATA_DIR}\n")
    for s in STEPS:
        if s["done"]():
            state = "DONE"
        elif s["code"] == "quality_check" and exists("processed", "quality_report.md"):
            state = "NOT PASSED (see report)"
        elif s.get("ready", lambda: True)():
            state = {"auto": "ready", "manual": "WAITING (manual)", "lock": "ready to lock (--confirm)"}[s["kind"]]
        else:
            state = "inputs missing"
        print(f"[{state:>26}] {s['title']}  ({s['code']})")
        if s.get("hint") and state != "DONE":
            print(f"{'':30}Hint: {s['hint']}")
    print("\nSummary:", f"IT postings 2026 = {count_lines(f('processed', 'it_postings_2026.jsonl'))},",
          f"test set = {count_lines(f('evaluation', 'test_2026.jsonl'))},",
          f"development set = {count_lines(f('evaluation', 'dev_2026.jsonl'))}")


def run_step(s, confirm=False):
    if s["kind"] == "manual" and s["code"] != "collect":
        print(f"'{s['title']}' is a manual step. {s.get('hint', '')}")
        return 1
    if s["kind"] == "lock":
        if s["done"]():
            print("The test set is already locked and will not be selected again.")
            return 0
        if not confirm:
            print("The test set is locked only ONCE. Run again with --confirm if you are sure.")
            return 1
    if not s.get("ready", lambda: True)():
        print(f"Inputs missing for '{s['title']}'.")
        return 1
    print(f"\n=== {s['title']} ===", flush=True)
    if s["commands"] == "export_power_bi":
        return export_power_bi()
    env = dict(os.environ, KLTN_DATA=DATA_DIR, PYTHONIOENCODING="utf-8")
    for cmd in s["commands"]:
        cwd = os.path.join(CODE, os.path.dirname(cmd[1]))
        r = subprocess.run([cmd[0], os.path.basename(cmd[1])] + cmd[2:], cwd=cwd, env=env)
        if r.returncode != 0:
            if s.get("allow_failure"):
                print(f"(Step '{s['code']}' did not pass. See the report.)")
            else:
                print(f"ERROR in command: {' '.join(cmd[1:])} (exit code {r.returncode})")
            return r.returncode
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command")
    c = sub.add_parser("run", help="run one step, or every ready automatic step with 'auto'")
    c.add_argument("step", choices=[s["code"] for s in STEPS] + ["auto"])
    c.add_argument("--confirm", action="store_true", help="required to lock the test set")
    args = ap.parse_args()
    if args.command != "run":
        return show_status()
    if args.step != "auto":
        sys.exit(run_step(STEP_BY_CODE[args.step], args.confirm))
    for s in STEPS:  # auto: run every ready automatic step, stop at the first manual step that is not done
        if s["done"]() and s["code"] not in ("clean", "quality_check", "extract_all", "skill_gap", "recommend",
                                             "power_bi", "dashboard", "evaluate"):
            continue
        if s["kind"] != "auto":
            if not s["done"]():
                print(f"\nStopped at a manual step or a step that needs confirmation: {s['title']}\n{s.get('hint', '')}")
                break
            continue
        if not s.get("ready", lambda: True)():
            print(f"\nStopped: inputs missing for {s['title']}.")
            break
        if run_step(s) != 0:
            if s["code"] == "quality_check" and STEP_BY_CODE["lock_test_set"]["done"]():
                continue  # the quality gate only matters before the test set is locked
            break
    print()
    show_status()


if __name__ == "__main__":
    main()
