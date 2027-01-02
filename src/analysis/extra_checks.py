# -*- coding: utf-8 -*-
"""Extra checks on the recommendations and the trends. The main results do not change.

  1. Training cost with other shares of working time spent on study (main result: 25%)
  2. Skills to hire for where hiring takes longer than the project deadline
  3. Why market data changes a recommendation (no supply data, or the trend label)
  4. Trends inside each source, because the two halves of 2026 have a different mix of sources
     (pooled bootstrap label, and Fisher exact test with the Benjamini-Hochberg correction)
  5. 2025 against 2026 as a share of all skill mentions, original dictionary only, because 2026 postings list
     more skills and the new names were added from 2026 postings
  6. Test set score weighted by the real share of each source, and tight labels with one vote per company

Usage: python src/analysis/extra_checks.py   (after skill_gap.py and recommend.py)
Output (results/): extra_training_wage.csv, extra_hiring_deadline.csv, extra_market_effect.csv,
  extra_trend_by_source.csv, extra_2025_2026_mentions.csv, extra_weighting.csv
"""
import copy
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recommend as R  # noqa: E402
from common import MAIN_CONFIG, data_path, icain_utils, load_base_taxonomy, read_jsonl  # noqa: E402
from skill_gap import (MAIN_SOURCES, bootstrap_shares, compute_gap, load_postings,  # noqa: E402
                       load_supply, posting_skill_matrix)

STUDY_SHARES = (0, 0.25, 0.5, 1.0)  # part of the working time used to study
MIN_POSTINGS = 5  # skills with fewer postings in the two halves are not tested


def save(rows, name):
    df = pd.DataFrame(rows)
    df.to_csv(data_path("results", name), index=False, encoding="utf-8-sig")
    print(f"\n{name}\n{df.to_string(index=False, max_rows=40)}")
    return df


def project_needs(cfg, staff, related, market):
    rows, _ = R.run_all(cfg, staff, related, market)
    return {(r["scenario"], r["skill"]): r for r in rows if r["type"] == "project_need"}


def changed(a, b):
    return [k for k in a if a[k]["recommendation"] != b[k]["recommendation"]]


def compare_two_groups(X1, X2, skill_list, n_boot, seed):
    """Share of postings in two groups, pooled over the sources, with a 95% bootstrap interval."""
    rng = np.random.default_rng(seed)
    d = -bootstrap_shares(X1, n_boot, rng) + bootstrap_shares(X2, n_boot, rng)
    lo, hi = np.percentile(d, 2.5, axis=0), np.percentile(d, 97.5, axis=0)
    return pd.DataFrame({"skill": skill_list, "share_before": X1.mean(0), "share_after": X2.mean(0),
                         "difference": X2.mean(0) - X1.mean(0),
                         "trend": np.where(lo > 0, "rising", np.where(hi < 0, "falling", "unclear"))})


def fisher_bh(X1, X2, skill_list, level=0.05):
    """Skills whose share differs between two groups: Fisher exact test, Benjamini-Hochberg at 5%."""
    n1, n2, tested = len(X1), len(X2), []
    for skill, a, b in zip(skill_list, X1.sum(0), X2.sum(0)):
        if a + b >= MIN_POSTINGS:
            tested.append((fisher_exact([[int(a), n1 - int(a)], [int(b), n2 - int(b)]])[1], skill))
    tested.sort()
    keep = max([i for i, (p, _) in enumerate(tested, 1) if p <= level * i / len(tested)], default=0)
    return len(tested), [s for _, s in tested[:keep]]


def names(keys):
    return "; ".join(f"{s} {k}" for s, k in keys)


def main():
    cfg, staff, related = R.load_company()
    market = R.load_market("main")
    base = project_needs(cfg, staff, related, market)
    without = project_needs(cfg, staff, related, R.NO_MARKET)

    rows = []
    for share in STUDY_SHARES:
        c = copy.deepcopy(cfg)
        c["training_time_share"] = share
        ch = changed(base, project_needs(c, staff, related, market))
        rows.append({"study_share": share, "training_cost_default": R.training_cost_per_month(c, "Java"),
                     "n_needs": len(base), "n_changed": len(ch), "changed": names(ch)})
    save(rows, "extra_training_wage.csv")

    rows = []
    for (sc, skill), r in base.items():
        if not r["n_hired"]:
            continue
        label = market["tight"].get(skill)
        normal, slow = R.hiring_cost(cfg, skill, False)[1], R.hiring_cost(cfg, skill, True)[1]
        due = r["needed_in_months"]
        status = "late" if (slow if label else normal) > due else ("late if tight" if label is None and slow > due else "in time")
        rows.append({"scenario": sc, "skill": skill, "n_hired": r["n_hired"], "needed_in_months": due,
                     "hiring_months": normal, "hiring_months_if_tight": slow,
                     "tight": "no supply data" if label is None else bool(label), "status": status})
    save(rows, "extra_hiring_deadline.csv")

    neutral_trend = dict(market, trend={})
    no_label = dict(market, tight={k: False for k in market["tight"]})
    neutral_tight = dict(market, tight={k: False for k in market["tight"]},
                         tightness_01={k: 0.5 for k in market["tightness_01"]})
    runs = {"no_market_data (against main)": changed(base, without),
            "trend set to unclear (against main)": changed(base, project_needs(cfg, staff, related, neutral_trend)),
            "tight label removed, index kept (against main)": changed(base, project_needs(cfg, staff, related, no_label)),
            "tight label and index set to neutral (against main)":
                changed(base, project_needs(cfg, staff, related, neutral_tight))}
    ch = runs["no_market_data (against main)"]
    runs["of the changes: skill without supply data and two possible answers"] = [k for k in ch if "/" in base[k]["recommendation"]]
    runs["of the changes: other"] = [k for k in ch if "/" not in base[k]["recommendation"]]
    save([{"check": k, "n": len(v), "skills": names(v)} for k, v in runs.items()], "extra_market_effect.csv")

    postings, skills = load_postings(MAIN_CONFIG)
    postings["month7"] = postings.month.astype(str).str[:7]
    skill_list = sorted(skills.skill.unique())
    rows, rising_sets = [], {}
    for label, sources in [("both", MAIN_SOURCES)] + [(s, (s,)) for s in MAIN_SOURCES]:
        t = postings[postings.source.isin(sources) & postings.month7.str.startswith("2026")]
        h1, h2 = t[t.month7 <= "2026-06"].id.tolist(), t[t.month7 >= "2026-07"].id.tolist()
        X1, X2 = posting_skill_matrix(h1, skills, skill_list), posting_skill_matrix(h2, skills, skill_list)
        d = compare_two_groups(X1, X2, skill_list, 1000, 1)
        up = d[d.trend == "rising"]
        seen = up[up.share_before > 0].sort_values("difference", ascending=False)
        n_tested, significant = fisher_bh(X1, X2, skill_list)
        rising_sets[label] = set(up.skill)
        rows.append({"sources": label, "n_first_half": len(h1), "n_second_half": len(h2),
                     "topcv_share_first_half": round((t[t.id.isin(h1)].source == "topcv").mean(), 3),
                     "topcv_share_second_half": round((t[t.id.isin(h2)].source == "topcv").mean(), 3),
                     "skills_per_posting_first_half": round(float(X1.sum(1).mean()), 2),
                     "skills_per_posting_second_half": round(float(X2.sum(1).mean()), 2),
                     "n_rising": len(up), "n_rising_with_zero_first_half": int((up.share_before == 0).sum()),
                     "n_falling": int((d.trend == "falling").sum()),
                     "n_tested_fisher": n_tested, "n_significant_fisher_bh": len(significant),
                     "significant_fisher_bh": "; ".join(significant),
                     "rising_seen_in_both_halves": "; ".join(seen.skill)})
    print("\nRising in both sources:", sorted(set.intersection(*(rising_sets[s] for s in MAIN_SOURCES))))
    save(rows, "extra_trend_by_source.csv")

    sp = pd.read_csv(data_path("results", "same_period_comparison.csv"), encoding="utf-8-sig")
    sp = sp[sp.skill.isin({s for group in load_base_taxonomy().values() for s in group})].copy()
    sp["share_before"], sp["share_after"] = sp.posting_share_before, sp.posting_share_after
    b, a = sp.share_before.sum(), sp.share_after.sum()
    print(f"\nSkills of the original dictionary per posting: 2025 {b:.2f}, TopCV July to October 2026 {a:.2f}")
    sp["mention_share_2025"], sp["mention_share_2026"] = sp.share_before / b, sp.share_after / a
    sp["ratio_postings"] = sp.share_after / sp.share_before
    sp["ratio_mentions"] = sp.mention_share_2026 / sp.mention_share_2025
    keep = ["Python", "SQL", "Docker", "Kubernetes", "CI/CD", "LLM", "Linux", "Azure", "AWS", "Java", "PHP", "C#", ".NET",
            "JavaScript", "React", "Photoshop"]
    save(sp[sp.skill.isin(keep)][["skill", "share_before", "share_after", "trend", "ratio_postings", "mention_share_2025",
                                  "mention_share_2026", "ratio_mentions"]].round(4), "extra_2025_2026_mentions.csv")

    # Weighting: sources in the test set, companies in the demand
    raw = pd.DataFrame(read_jsonl(data_path("processed", "it_postings_2026.jsonl")))
    weight = raw.source.value_counts(normalize=True)
    gold = icain_utils.docs_to_id_map(read_jsonl(data_path("skills", "gold", "gold_2026.jsonl")))
    source_of = {d["id"]: d["source"] for d in read_jsonl(data_path("evaluation", "test_2026.jsonl"))}
    rows = []
    for config in ("EXP01", "EXP05", "EXP06", "EXP06b"):
        pred = {d["id"]: d["entities"] for d in read_jsonl(data_path("skills", "predictions", "test", f"{config}.jsonl"))}
        total = np.zeros(3)
        for source in sorted(set(source_of.values())):
            ids = [i for i in gold if source_of[i] == source]
            m = icain_utils.evaluate({i: gold[i] for i in ids}, {i: pred.get(i, []) for i in ids})["normalized"]
            total += weight[source] / len(ids) * np.array([m["tp"], m["fp"], m["fn"]])
        plain = icain_utils.evaluate(gold, {i: pred.get(i, []) for i in gold})["normalized"]["f1"]
        rows.append({"check": f"micro-F1 {config}", "main": round(plain, 3),
                     "weighted": round(2 * total[0] / (2 * total[0] + total[1] + total[2]), 3)})
    company = raw.company.fillna("").str.lower().str.strip()
    raw["voter"] = company.where(company != "", raw.id)
    one_vote = skills.merge(raw[["id", "voter"]], on="id").groupby("skill").voter.nunique().rename("n_postings").reset_index()
    g = compute_gap(one_vote, load_supply(["2026Q1", "2026Q2"])[0]).set_index("skill")
    rows.append({"check": "tight labels that change with one vote per company", "main": len(market["tight"]),
                 "weighted": "; ".join(k for k, v in market["tight"].items() if bool(g.tight.get(k)) != bool(v))})
    save(rows, "extra_weighting.csv")


if __name__ == "__main__":
    main()
