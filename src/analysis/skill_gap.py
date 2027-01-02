# -*- coding: utf-8 -*-
"""Demand, supply, skill gap index, trends and sensitivity analysis (thesis section 3.6).

Inputs:
  skills/posting_skills_<MAIN_CONFIG>.csv (and _EXP01.csv for sensitivity)   from extract_skills.py apply
  processed/it_postings_2026.jsonl                                    from merge_clean.py
  data/github_innovation_graph/{languages,topics}.csv                 (Vietnam, 2026 Q1 and Q2)
  configs/github_skill_mapping.csv                                    (thesis appendix B)
  data/icain/it_subset.jsonl                                          (VietJobs 2025, same-period comparison)
Usage: python src/analysis/skill_gap.py [--config EXP06] [--quarters 2026Q1,2026Q2] [--bootstrap 1000]
Output (results/, UTF-8 CSV with BOM for Power BI):
  demand.csv, supply_github.csv, skill_gap.csv (every variant), gap_sensitivity.csv,
  monthly_trends.csv, trends.csv, same_period_comparison.csv, skill_gap_summary.md
"""
import argparse
import math
import os

import numpy as np
import pandas as pd
from scipy.stats import chi2, norm

import sys  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # src/ for common, icain_utils
from common import MAIN_CONFIG, GITHUB_DIR, ICAIN_DIR, CATEGORY_LABELS, CONFIG_DIR, icain_utils, read_jsonl, data_path

MAIN_SOURCES = ("topcv", "careerviet")  # the two sites sampled evenly over the whole year (section 3.2.1)
MIN_TREND_POSTINGS = 30  # a trend is concluded only for skills with at least this many postings in the two groups


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def load_postings(config):
    postings = pd.DataFrame(read_jsonl(data_path("processed", "it_postings_2026.jsonl")))
    if "seniority_std" in postings:  # seniority standardised in merge_clean.py
        postings["seniority"] = postings["seniority_std"]
    postings = postings[["id", "source", "estimated_month", "seniority"]].rename(columns={"estimated_month": "month"})
    skills = pd.read_csv(data_path("skills", f"posting_skills_{config}.csv"), encoding="utf-8-sig")
    return postings, skills[["id", "skill", "category"]].drop_duplicates()


def load_supply(quarters):
    mapping = pd.read_csv(os.path.join(CONFIG_DIR, "github_skill_mapping.csv"), encoding="utf-8-sig").fillna("")
    L = pd.read_csv(os.path.join(GITHUB_DIR, "languages.csv"))
    T = pd.read_csv(os.path.join(GITHUB_DIR, "topics.csv"))
    L["period"] = L.year.astype(str) + "Q" + L.quarter.astype(str)
    T["period"] = T.year.astype(str) + "Q" + T.quarter.astype(str)
    L = L[(L.iso2_code == "VN") & L.period.isin(quarters)]
    T = T[(T.iso2_code == "VN") & T.period.isin(quarters)]
    rows = []
    for _, g in mapping[mapping.github_table != ""].iterrows():
        src, col = (L, "language") if g.github_table == "languages" else (T, "topic")
        names = g.github_name.split("|")
        by_quarter = src[src[col].isin(names)].groupby("period").num_pushers.sum()
        if len(by_quarter) == 0:
            continue
        # Mean over the quarters with data (GitHub only publishes topics above a threshold,
        # so a missing quarter does not mean zero)
        rows.append({"skill": g.skill, "category": g.category, "github_table": g.github_table,
                     "github_name": g.github_name, "developers": float(by_quarter.mean()),
                     "n_quarters_with_data": int(len(by_quarter)), "note": g.note})
    return pd.DataFrame(rows), mapping


# --------------------------------------------------------------------------- #
# Gap index
# --------------------------------------------------------------------------- #
def compute_gap(demand, supply, method="share_diff", threshold=0.25):
    """demand: DataFrame skill, n_postings. supply: DataFrame skill, github_table, developers.
    Computed separately for each GitHub table."""
    d = supply.merge(demand, on="skill", how="inner")
    d = d[d.n_postings > 0].copy()
    out = []
    for table, g in d.groupby("github_table"):
        g = g.copy()
        g["demand_share"] = g.n_postings / g.n_postings.sum()
        g["supply_share"] = g.developers / g.developers.sum()
        if method == "share_diff":
            g["gap_index"] = g.demand_share - g.supply_share
        elif method == "rank_diff":  # supply rank minus demand rank (rank 1 = highest); positive = demand ranks higher
            g["gap_index"] = g.supply_share.rank(ascending=False) - g.demand_share.rank(ascending=False)
        elif method == "log_ratio":
            g["gap_index"] = np.log(g.demand_share / g.supply_share)
        g["rank"] = g.gap_index.rank(ascending=False, method="first").astype(int)
        n_tight = math.ceil(threshold * len(g))
        g["tight"] = (g["rank"] <= n_tight) & (g.gap_index > 0)
        # Tightness from 0 to 1 by rank within the table (tightest = 1), used in the priority score (section 3.7.2)
        g["tightness_01"] = 1.0 if len(g) == 1 else 1 - (g["rank"] - 1) / (len(g) - 1)
        out.append(g)
    return pd.concat(out) if out else pd.DataFrame()


def count_demand(postings, skills, sources=None, months=None):
    t = postings
    if sources:
        t = t[t.source.isin(sources)]
    if months:
        t = t[t.month.astype(str).str[:7].isin(months)]
    k = skills[skills.id.isin(t.id)]
    return k.groupby("skill").id.nunique().rename("n_postings").reset_index(), len(t)


# --------------------------------------------------------------------------- #
# Bootstrap resampling for trends
# --------------------------------------------------------------------------- #
def posting_skill_matrix(ids, skills, skill_list):
    """Posting x skill matrix (1 if the posting mentions the skill)."""
    idx = {i: r for r, i in enumerate(ids)}
    col = {s: c for c, s in enumerate(skill_list)}
    X = np.zeros((len(ids), len(skill_list)), dtype=np.float32)
    for i, s in zip(skills.id, skills.skill):
        if i in idx and s in col:
            X[idx[i], col[s]] = 1
    return X


def bootstrap_shares(X, n_boot, rng):
    n = X.shape[0]
    W = rng.multinomial(n, np.full(n, 1 / n), size=n_boot).astype(np.float32)
    return (W @ X) / n  # n_boot x number of skills


def label_trend(out, labels):
    """Trend label. Many skills are tested at once, so the p-values are adjusted with the Benjamini-Hochberg method;
    a trend needs an adjusted p-value of at most 5%. Skills with too few postings are not tested and stay 'unclear'."""
    tested = out[out.n_mentions >= MIN_TREND_POSTINGS].sort_values("p_value", ascending=False)
    adjusted = (tested.p_value * len(tested) / np.arange(len(tested), 0, -1)).cummin().clip(upper=1)
    out["p_adjusted"] = adjusted.reindex(out.index)
    clear = out.p_adjusted <= 0.05
    return np.where(clear & (out.difference > 0), labels[0], np.where(clear & (out.difference < 0), labels[1], "unclear"))


def cmh_p_values(groups):
    """Cochran-Mantel-Haenszel test for each skill (continuity corrected), stratified by source. It stays valid when
    one group is small (36 TopCV postings in the first half of 2026), where the bootstrap interval is too narrow."""
    diff = var = 0.0
    for a, b in groups:
        n1, n2, m = len(a), len(b), a.sum(0) + b.sum(0)
        n = n1 + n2
        diff = diff + b.sum(0) - n2 * m / n
        var = var + n1 * n2 * m * (n - m) / (n ** 2 * (n - 1))
    return chi2.sf(np.maximum(np.abs(diff) - 0.5, 0) ** 2 / np.where(var > 0, var, np.inf), 1)


def compare_within_sources(groups, skill_list, n_boot, seed, labels=("rising", "falling")):
    """Compare two periods inside each source, then average the differences with the Mantel-Haenszel weight
    n1*n2/(n1+n2). The mix of sources differs between the periods, so pooling would compare sources, not time.
    groups: [(matrix before, matrix after), ...], one pair per source."""
    rng = np.random.default_rng(seed)
    w = np.array([len(a) * len(b) / (len(a) + len(b)) for a, b in groups])
    w = w / w.sum()
    before = sum(k * a.mean(0) for k, (a, _) in zip(w, groups))
    after = sum(k * b.mean(0) for k, (_, b) in zip(w, groups))
    d = sum(k * (bootstrap_shares(b, n_boot, rng) - bootstrap_shares(a, n_boot, rng)) for k, (a, b) in zip(w, groups))
    out = pd.DataFrame({"skill": skill_list, "share_before": before, "share_after": after, "difference": after - before,
                        "ci95_low": np.percentile(d, 2.5, axis=0), "ci95_high": np.percentile(d, 97.5, axis=0),
                        "n_mentions": sum(a.sum(0) + b.sum(0) for a, b in groups).astype(int),
                        "p_value": cmh_p_values(groups)})
    out["trend"] = label_trend(out, labels)
    return out


def compare_mention_shares(XA, XB, skill_list, n_boot, seed, labels):
    """Compare the share of each skill among all skill mentions. Postings of the two data sets list a different
    number of skills, so the share of postings would rise for almost every skill."""
    rng = np.random.default_rng(seed)

    def boot(X):
        m = bootstrap_shares(X, n_boot, rng)
        return m / m.sum(1, keepdims=True)
    d = boot(XB) - boot(XA)
    a, b = XA.sum(0) / XA.sum(), XB.sum(0) / XB.sum()
    out = pd.DataFrame({"skill": skill_list, "share_before": a, "share_after": b, "difference": b - a,
                        "ci95_low": np.percentile(d, 2.5, axis=0), "ci95_high": np.percentile(d, 97.5, axis=0),
                        "posting_share_before": XA.mean(0), "posting_share_after": XB.mean(0),
                        "n_mentions": (XA.sum(0) + XB.sum(0)).astype(int),
                        "p_value": 2 * norm.sf(np.abs(b - a) / np.maximum(d.std(0), 1e-12))})
    out["trend"] = label_trend(out, labels)
    return out


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", dest="config", default=MAIN_CONFIG, help="skill extraction configuration")
    ap.add_argument("--quarters", dest="quarters", default="2026Q1,2026Q2", help="GitHub quarters used as supply")
    ap.add_argument("--bootstrap", dest="n_boot", type=int, default=1000, help="number of bootstrap samples")
    ap.add_argument("--demand-period", dest="demand_period", default="all", choices=["all", "two_sources"],
                    help="all: every source, the whole of 2026 (default). two_sources: TopCV and CareerViet "
                         "in the months of the GitHub quarters (original design)")
    args = ap.parse_args()
    quarters = args.quarters.split(",")
    period_months = [f"{q[:4]}-{m:02d}" for q in quarters for m in range(3 * int(q[-1]) - 2, 3 * int(q[-1]) + 1)]

    postings, skills = load_postings(args.config)
    skill_category = skills.drop_duplicates("skill").set_index("skill").category
    supply, mapping = load_supply(quarters)
    supply.to_csv(data_path("results", "supply_github.csv"), index=False, encoding="utf-8-sig")

    # ---- 1. Demand (every source, whole year) by source and seniority ----
    postings["month7"] = postings.month.astype(str).str[:7]
    k = skills.merge(postings, on="id")
    total = len(postings)
    dem = k.groupby(["skill", "category"]).id.nunique().rename("n_postings").reset_index()
    dem["posting_share"] = dem.n_postings / total
    dem["category_name"] = dem.category.map(CATEGORY_LABELS)
    dem["has_supply_data"] = dem.skill.isin(supply.skill)
    dem.sort_values("n_postings", ascending=False).to_csv(data_path("results", "demand.csv"), index=False,
                                                          encoding="utf-8-sig")
    total_by_source = postings.groupby("source").id.nunique()
    dem_src = k.groupby(["skill", "category", "source"]).id.nunique().rename("n_postings").reset_index()
    dem_src["source_posting_share"] = dem_src.n_postings / dem_src.source.map(total_by_source)
    dem_src.to_csv(data_path("results", "demand_by_source.csv"), index=False, encoding="utf-8-sig")
    k.groupby(["skill", "category", "seniority"], dropna=False).id.nunique().rename("n_postings").reset_index() \
        .to_csv(data_path("results", "demand_by_level.csv"), index=False, encoding="utf-8-sig")

    # ---- 2. Gap: main variant and sensitivity variants (section 3.6.4) ----
    if args.demand_period == "all":
        SRC, MON = None, None
        other = ("source=two_sources_github_period", dict(method="share_diff", threshold=0.25, sources=MAIN_SOURCES,
                                                          months=period_months, config=args.config))
    else:
        SRC, MON = MAIN_SOURCES, period_months
        other = ("source=all_full_year", dict(method="share_diff", threshold=0.25, sources=None, months=None,
                                              config=args.config))
    variants = [("main", dict(method="share_diff", threshold=0.25, sources=SRC, months=MON, config=args.config))]
    variants += [(f"method={c}", dict(method=c, threshold=0.25, sources=SRC, months=MON, config=args.config))
                 for c in ("rank_diff", "log_ratio")]
    variants += [(f"threshold={q:.0%}", dict(method="share_diff", threshold=q, sources=SRC, months=MON,
                                             config=args.config))
                 for q in (0.20, 0.33)]
    variants += [("source=topcv", dict(method="share_diff", threshold=0.25, sources=("topcv",), months=MON,
                                       config=args.config)),
                 ("source=no_indeed", dict(method="share_diff", threshold=0.25,
                                           sources=tuple(sorted(set(postings.source) - {"indeed"})), months=MON,
                                           config=args.config)),
                 other]
    if args.config != "EXP01" and os.path.exists(data_path("skills", "posting_skills_EXP01.csv")):
        variants.append(("config=EXP01", dict(method="share_diff", threshold=0.25, sources=SRC, months=MON,
                                              config="EXP01")))
    results, n_postings_by_variant = [], {}
    for name, v in variants:
        _, skills_v = load_postings(v["config"]) if v["config"] != args.config else (None, skills)
        demand, n = count_demand(postings, skills_v, v["sources"], v["months"])
        n_postings_by_variant[name] = n
        g = compute_gap(demand, supply, v["method"], v["threshold"])
        if g.empty:
            continue
        g["variant"], g["method"], g["tight_threshold"] = name, v["method"], v["threshold"]
        g["data_source"] = "+".join(v["sources"]) if v["sources"] else "all"
        g["data_period"] = ",".join(quarters) if v["months"] else "full_year_2026"
        g["extraction_config"] = v["config"]
        g["n_postings_period"] = n
        results.append(g)
    gap = pd.concat(results)
    gap["category_name"] = gap.category.map(CATEGORY_LABELS)
    gap.to_csv(data_path("results", "skill_gap.csv"), index=False, encoding="utf-8-sig")

    main_run = gap[gap.variant == "main"].set_index("skill")
    sens = []
    for name, _ in variants[1:]:
        g = gap[gap.variant == name].set_index("skill")
        common_skills = main_run.index.intersection(g.index)
        if len(common_skills) == 0:
            continue
        same = (main_run.loc[common_skills, "tight"] == g.loc[common_skills, "tight"]).mean()
        rho = []
        for table in ("languages", "topics"):
            c2 = [s for s in common_skills if main_run.loc[s, "github_table"] == table]
            if len(c2) >= 3:
                rho.append(main_run.loc[c2, "gap_index"].rank().corr(g.loc[c2, "gap_index"].rank()))
        sens.append({"variant": name, "n_common_skills": len(common_skills), "share_same_tight_label": round(same, 3),
                     "spearman_languages": round(rho[0], 3) if len(rho) > 0 else None,
                     "spearman_topics": round(rho[1], 3) if len(rho) > 1 else None,
                     "skills_tight_label_changed": "; ".join(s for s in common_skills
                                                             if main_run.loc[s, "tight"] != g.loc[s, "tight"])})
    pd.DataFrame(sens).to_csv(data_path("results", "gap_sensitivity.csv"), index=False, encoding="utf-8-sig")

    # ---- 3. Monthly trends and first half versus second half of the year (TopCV + CareerViet) ----
    tc = postings[postings.source.isin(MAIN_SOURCES) & postings.month7.str.startswith("2026")]
    per_month = tc.groupby("month7").id.nunique().rename("n_postings_month")
    mt = skills.merge(tc[["id", "month7"]], on="id").groupby(["skill", "month7"]).id.nunique() \
        .rename("n_postings").reset_index()
    mt = mt.merge(per_month, left_on="month7", right_index=True)
    mt["posting_share"] = mt.n_postings / mt.n_postings_month
    mt["category"] = mt.skill.map(skill_category)
    mt.rename(columns={"month7": "month"}).to_csv(data_path("results", "monthly_trends.csv"), index=False,
                                                  encoding="utf-8-sig")
    skill_list = sorted(skills.skill.unique())
    h1 = tc[tc.month7 <= "2026-06"].id.tolist()
    h2 = tc[tc.month7 >= "2026-07"].id.tolist()
    halves = [(g[g.month7 <= "2026-06"].id.tolist(), g[g.month7 >= "2026-07"].id.tolist())
              for _, g in tc.groupby("source")]
    halves = [(a, b) for a, b in halves if a and b]
    if halves:
        trend = compare_within_sources([(posting_skill_matrix(a, skills, skill_list),
                                         posting_skill_matrix(b, skills, skill_list)) for a, b in halves],
                                       skill_list, args.n_boot, 1)
        trend["n_postings_h1"], trend["n_postings_h2"] = len(h1), len(h2)
    else:
        trend = pd.DataFrame({"skill": skill_list, "trend": "unclear"})
        print("Not enough postings in both halves of the year to compute trends: every skill is marked 'unclear'.")
    trend["category"] = trend.skill.map(skill_category)
    trend.to_csv(data_path("results", "trends.csv"), index=False, encoding="utf-8-sig")

    # ---- 4. Near same-period comparison: VietJobs 2025 versus TopCV July to October 2026 (section 3.3.2) ----
    import name_matching
    from extract_skills import add_ai_skills, load_review_decisions, filter_generic_ai, updated_taxonomy
    from common import load_base_taxonomy
    vj = read_jsonl(os.path.join(ICAIN_DIR, "it_subset.jsonl"))
    tax = load_base_taxonomy() if args.config == "EXP01" else updated_taxonomy(load_base_taxonomy(),
                                                                              load_review_decisions()[0])
    gaz = icain_utils.build_gazetteer(tax)
    rows = []
    for d in vj:
        text = f"{d.get('job_title') or ''}\n{d.get('text') or ''}"
        ents = name_matching.match(text, gaz)
        if args.config == "EXP07":
            ents = filter_generic_ai(text, add_ai_skills(text, ents))
        rows += [{"id": "vj:" + d["id"], "skill": s} for s in {e["canonical"] for e in ents}]
    skills_vj = pd.DataFrame(rows)
    t26 = postings[(postings.source == "topcv")
                   & postings.month7.isin([f"2026-{m:02d}" for m in range(7, 11)])].id.tolist()
    if t26:
        # Only the skills of the original ICAIN dictionary: names added from the 2026 postings would favour 2026
        base = {c for names in load_base_taxonomy().values() for c in names}
        base_list = [k for k in skill_list if k in base]
        sp = compare_mention_shares(posting_skill_matrix(["vj:" + d["id"] for d in vj], skills_vj, base_list),
                                    posting_skill_matrix(t26, skills, base_list), base_list,
                                    args.n_boot, 2, labels=("up", "down"))
        sp["n_postings_2025"], sp["n_postings_2026"] = len(vj), len(t26)
        sp["category"] = sp.skill.map(skill_category)
        sp.to_csv(data_path("results", "same_period_comparison.csv"), index=False, encoding="utf-8-sig")

    # ---- Summary ----
    L = [f"# Supply and demand gap summary (configuration {args.config}, GitHub supply {', '.join(quarters)})", "",
         f"- IT postings 2026: {total}. In the main period ("
         + ("every source, the whole of 2026" if args.demand_period == "all"
            else f"TopCV + CareerViet, {period_months[0]} to {period_months[-1]}")
         + f"): {n_postings_by_variant.get('main')}",
         f"- Skills with supply data: {len(supply)}/{len(mapping)}. With both supply and demand in the main period: "
         f"{len(main_run)}",
         "- Trend (second half versus first half of 2026): "
         + (", ".join(f"{k} {v}" for k, v in trend.trend.value_counts().items())), "",
         "## Tightest skills (main variant)", "",
         "| GitHub table | Skill | Demand share | Supply share | Index | Tight |", "|---|---|---|---|---|---|"]
    for _, r in main_run.reset_index().sort_values(["github_table", "rank"]).groupby("github_table").head(8).iterrows():
        L.append(f"| {r.github_table} | {r.skill} | {r.demand_share:.1%} | {r.supply_share:.1%} | {r.gap_index:+.3f} | "
                 f"{'yes' if r.tight else ''} |")
    L += ["", "## Sensitivity", "",
          "| Variant | Common skills | Same tight label | Spearman languages | Spearman topics |",
          "|---|---|---|---|---|"]
    L += [f"| {r['variant']} | {r['n_common_skills']} | {r['share_same_tight_label']:.0%} | "
          f"{r['spearman_languages']} | {r['spearman_topics']} |" for r in sens]
    open(data_path("results", "skill_gap_summary.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
