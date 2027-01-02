# -*- coding: utf-8 -*-
"""Hiring, training or monitoring recommendations for the simulated company (thesis section 3.7).

Inputs:
  configs/simulated_company.json      cost, time and three scenarios (assumptions, thesis appendix C)
  configs/simulated_employees.csv     skills and proficiency of each employee (generated on first run, replaceable)
  configs/related_skills.csv          related skill pairs (thesis appendix D)
  results/skill_gap.csv, trends.csv, demand.csv   from skill_gap.py
Usage: python src/analysis/recommend.py
Output (results/, for Power BI):
  pbi_employee_skills.csv, pbi_project_demand.csv, pbi_recommendations.csv, pbi_reskilling.csv,
  pbi_recommendation_sensitivity.csv, market_data_value.csv, recommendation_summary.md
"""
import argparse
import copy
import csv
import json
import os
import random
from collections import defaultdict

import pandas as pd

import sys  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # src/ for common, icain_utils
from common import CATEGORY_LABELS, CONFIG_DIR, write_csv, data_path, load_base_taxonomy

CATEGORY_OF = {c: n for n, s in load_base_taxonomy().items() for c in s}


TREND_TEXT = {"rising": "rising", "unclear": "with no clear change", "falling": "falling"}
TREND_SCORE = {"rising": 1.0, "unclear": 0.5, "falling": 0.0}


def money(x):
    return f"{x:,.0f} VND"


# --------------------------------------------------------------------------- #
# Company data
# --------------------------------------------------------------------------- #
def load_company():
    cfg = json.load(open(os.path.join(CONFIG_DIR, "simulated_company.json"), encoding="utf-8"))
    path = os.path.join(CONFIG_DIR, "simulated_employees.csv")
    if not os.path.exists(path):  # generated on first run, with a fixed seed so that reruns give the same result
        rng = random.Random(2026)
        rows, counter = [], 0
        for team in cfg["teams"]:
            for _ in range(team["headcount"]):
                counter += 1
                emp_id = f"EMP{counter:03d}"
                for skill, (lo, hi) in team["skill"].items():
                    if rng.random() <= cfg["skill_coverage_rate"] or skill == list(team["skill"])[0]:
                        rows.append({"employee_id": emp_id, "team": team["team"], "skill": skill,
                                     "level": rng.randint(lo, hi)})
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=["employee_id", "team", "skill", "level"])
            w.writeheader(); w.writerows(rows)
    staff = pd.read_csv(path, encoding="utf-8-sig")
    related = defaultdict(set)
    for r in csv.DictReader(open(os.path.join(CONFIG_DIR, "related_skills.csv"), encoding="utf-8-sig")):
        related[r["skill_a"]].add(r["skill_b"]); related[r["skill_b"]].add(r["skill_a"])
    unknown = sorted(({k for k in staff.skill} | {n[0] for sc in cfg["scenario"].values() for n in sc["demand"]})
                     - set(CATEGORY_OF))
    if unknown:
        raise SystemExit(f"Skill names not in the dictionary: {unknown}")
    return cfg, staff, related


# --------------------------------------------------------------------------- #
# Market data
# --------------------------------------------------------------------------- #
def load_market(variant="main"):
    gap = pd.read_csv(data_path("results", "skill_gap.csv"), encoding="utf-8-sig")
    gap = gap[gap.variant == variant].set_index("skill")
    trends = pd.read_csv(data_path("results", "trends.csv"), encoding="utf-8-sig").set_index("skill")
    return {"tight": gap.tight.to_dict(), "gap_index": gap.gap_index.to_dict(),
            "tightness_01": gap.tightness_01.to_dict(), "trend": trends.trend.to_dict()}


NO_MARKET = {"tight": {}, "gap_index": {}, "tightness_01": {}, "trend": {}, "no_market": True}


# --------------------------------------------------------------------------- #
# Recommendation rules (Table 3.7)
# --------------------------------------------------------------------------- #
def hiring_cost(cfg, skill, tight):
    category = CATEGORY_OF[skill]
    cost = cfg["hiring_cost_per_person"].get(category, cfg["hiring_cost_per_person"]["default"])
    months = cfg["hiring_months"].get(category, cfg["hiring_months"]["default"])
    if tight:
        cost, months = cost * cfg["tight_market_multiplier"]["cost"], months * cfg["tight_market_multiplier"]["time"]
    return cost, months


def training_cost_per_month(cfg, skill):
    """Course fee plus the salary paid for the working hours spent on learning."""
    salary = cfg["monthly_salary"].get(CATEGORY_OF[skill], cfg["monthly_salary"]["default"])
    return cfg["training_cost_per_month"] + cfg["training_time_share"] * salary


def training_candidates(cfg, staff, related, skill, level, used):
    """People who can be trained to the required level: they know the skill below that level,
    or know a related skill at a high enough level."""
    out = []
    has = staff[staff.skill == skill].set_index("employee_id").level.to_dict()
    for emp, m in has.items():
        if m < level and emp not in used:
            out.append((emp, m, f"knows {skill} at level {m}"))
    rel = staff[staff.skill.isin(related.get(skill, set())) & (staff.level >= cfg["min_level_of_related_skill"])]
    for emp, g in rel.groupby("employee_id"):
        if emp in has or emp in used:
            continue
        r = g.sort_values("level", ascending=False).iloc[0]
        out.append((emp, cfg["start_level_from_related_skill"], f"knows {r.skill} at level {r.level} (related)"))
    out.sort(key=lambda x: -x[1])  # prefer people at a higher level (faster to train)
    return out


def decide(cfg, staff, related, skill, n_needed, level, needed_in, tight, used):
    qualified = staff[(staff.skill == skill) & (staff.level >= level)].employee_id.tolist()
    short = max(0, n_needed - len(qualified))
    hire_cost, hire_months = hiring_cost(cfg, skill, tight)
    res = {"n_qualified": len(qualified), "n_short": short, "hiring_cost_per_person": hire_cost,
           "hiring_months": hire_months, "n_trained": 0, "trainees": "", "training_months": None,
           "training_cost_per_person": None, "n_hired": 0}
    if short == 0:
        return dict(res, recommendation="Sufficient staff", rule="R1: enough staff at the required level"), []
    late = hire_months > needed_in  # a new employee would arrive after the deadline: cover the gap by outsourcing
    hire_name = "Outsource + hire" if late else "Hire"
    late_part = (f"; hiring takes {hire_months:g} months, longer than the {needed_in:g} month deadline, so short-term "
                 f"outsourcing is needed first (R9)") if late else ""
    cand = training_candidates(cfg, staff, related, skill, level, used)[:short]
    if not cand:
        if tight is None:
            return dict(res, n_hired=short, recommendation="Hire / Hire early",
                        rule="R5/R6: nobody is available to be trained up, and without supply data it is unknown "
                             "whether the market is tight"), []
        if tight:
            return dict(res, n_hired=short, recommendation=hire_name if late else "Hire early",
                        rule="R6: nobody is available to be trained up and the market is tight: hire early and accept "
                             f"a higher cost{late_part}"), []
        return dict(res, n_hired=short, recommendation=hire_name,
                    rule=f"R5: nobody is available to be trained up, the market is not tight{late_part}"), []
    # Training time and cost follow the slowest person in the selected group
    per_level_cfg = cfg["training_months_per_level"]
    per_level = per_level_cfg.get(CATEGORY_OF[skill], per_level_cfg["default"]) \
        if isinstance(per_level_cfg, dict) else per_level_cfg
    months = max((level - m) * per_level for _, m, _ in cand)
    train_cost = months * training_cost_per_month(cfg, skill)
    res.update(n_trained=len(cand), trainees="; ".join(f"{a} ({c})" for a, _, c in cand),
               training_months=months, training_cost_per_person=train_cost)
    remaining = short - len(cand)
    hire_part = (f"; hire {remaining} more because not enough people can be trained{late_part}") if remaining else ""
    if months > needed_in:
        return dict(res, n_trained=0, n_hired=short, recommendation=f"{hire_name} + long-term training",
                    rule=f"R4: training takes {months:g} months, not in time for the {needed_in:g} month "
                         f"deadline{late_part}"), []
    if train_cost < hire_cost:
        return dict(res, n_hired=remaining, recommendation="Train" + ("" if not remaining else
                                                                               " + outsource + hire" if late else " + hire"),
                    rule=f"R2: training is in time and cheaper than hiring{hire_part}"), [a for a, _, _ in cand]
    if late:  # training is in time and hiring is not: train even when it costs more
        return dict(res, n_hired=remaining, recommendation="Train" + (" + outsource + hire" if remaining else ""),
                    rule=f"R2: training is in time, hiring is not{hire_part}"), [a for a, _, _ in cand]
    return dict(res, n_trained=0, n_hired=short, recommendation="Hire",
                rule="R3: training is in time but not cheaper than hiring"), []


def scenario_recommendations(cfg, staff, related, sc_id, market):
    sc = cfg["scenario"][sc_id]
    w = cfg["priority_weights"]
    no_market = market.get("no_market", False)

    def priority(skill, n_needed, level):
        """Priority score (section 3.7.2). It does not depend on who is trained for the other skills."""
        n_ok = staff[(staff.skill == skill) & (staff.level >= level)].employee_id.nunique()
        tightness = market["tightness_01"].get(skill, 0.5) if skill in market["tight"] and not no_market else 0.5
        return (w["internal_gap"] * max(0, n_needed - n_ok) / n_needed + w["tightness"] * tightness
                + w["trend"] * TREND_SCORE[market["trend"].get(skill, "unclear")])

    # One person is trained for one skill only. Skills with a higher priority score choose first; on a tie, the
    # skill needed earlier, then the order in the configuration file.
    position = {n[0]: i for i, n in enumerate(sc["demand"])}
    ordered = sorted(sc["demand"], key=lambda n: (-round(priority(n[0], n[1], n[2]), 6), n[3], position[n[0]]))
    rows, used = [], set()
    for skill, n_needed, level, needed_in in ordered:
        has_supply = skill in market["tight"]
        if no_market:
            tight = False
        else:
            tight = bool(market["tight"][skill]) if has_supply else None
        trend = market["trend"].get(skill, "unclear")
        if tight is None:  # no supply data: evaluate both cases (section 3.7.1)
            a, used_a = decide(cfg, staff, related, skill, n_needed, level, needed_in, True, set(used))
            b, used_b = decide(cfg, staff, related, skill, n_needed, level, needed_in, False, set(used))
            if a["recommendation"] == b["recommendation"]:
                res, used_now, caution = b, used_b, ""
            else:
                res = dict(b, recommendation=f"{b['recommendation']} (if not tight) / {a['recommendation']} (if tight)",
                           rule=f"{b['rule']} | {a['rule']}")
                used_now, caution = used_b, "no supply data, the recommendation depends on the market"
        else:
            res, used_now = decide(cfg, staff, related, skill, n_needed, level, needed_in, tight, set(used))
            caution = ""
        used |= set(used_now)
        score = priority(skill, n_needed, level)
        market_txt = ("market data not used" if no_market else
                      ("no supply data" if tight is None else
                       f"market {'tight' if tight else 'not tight'} (index {market['gap_index'][skill]:+.3f})")
                      + f", trend {TREND_TEXT[trend]}")
        explanation = (f"Recommendation: {res['recommendation']}. Reason: the project needs {n_needed} {skill} staff at "
                       f"level {level} within {needed_in:g} months; the company has {res['n_qualified']} qualified, "
                       f"{res['n_short']} short; {market_txt}. Rule: {res['rule']}. Assumptions: hiring one person "
                       f"costs {money(res['hiring_cost_per_person'])} and takes {res['hiring_months']:g} months"
                       + (f"; training takes {res['training_months']:g} months and "
                          f"{money(res['training_cost_per_person'])} per person"
                          if res["training_cost_per_person"] is not None else "") + ".")
        rows.append(dict(res, scenario=sc_id, scenario_name=sc["name"], skill=skill, category=CATEGORY_OF[skill],
                         category_name=CATEGORY_LABELS[CATEGORY_OF[skill]], type="project_need", n_needed=n_needed,
                         required_level=level, needed_in_months=needed_in, tight=("" if tight is None else tight),
                         trend=trend, priority_score=round(score, 3), explanation=explanation, caution=caution))
    rows.sort(key=lambda r: position[r["skill"]])
    # Skills the market needs without a current project: monitor or not a priority (last two rows of Table 3.7)
    project_skills = {n[0] for n in sc["demand"]}
    demand = pd.read_csv(data_path("results", "demand.csv"), encoding="utf-8-sig")
    top = [k for k in demand.sort_values("n_postings", ascending=False).skill if k not in project_skills][:20]
    top += [k for k, v in market["trend"].items() if v == "rising" and k not in project_skills and k not in top]
    for skill in top:
        if skill not in CATEGORY_OF:
            continue
        trend = market["trend"].get(skill, "unclear")
        rec = "Monitor" if trend == "rising" else "Not a priority"
        tightness = 0.5 if (no_market or skill not in market["tight"]) else market["tightness_01"].get(skill, 0.5)
        score = w["tightness"] * tightness + w["trend"] * TREND_SCORE[trend]
        rows.append({"scenario": sc_id, "scenario_name": sc["name"], "skill": skill, "category": CATEGORY_OF[skill],
                     "category_name": CATEGORY_LABELS[CATEGORY_OF[skill]], "type": "market_need",
                     "recommendation": rec,
                     "rule": "R7: no project needs it yet, demand is rising" if trend == "rising" else
                     "R8: no project needs it yet, demand is flat or falling", "trend": trend,
                     "tight": "" if no_market or skill not in market["tight"] else bool(market["tight"][skill]),
                     "priority_score": round(score, 3),
                     "explanation": f"Recommendation: {rec}. Reason: no project needs {skill} yet; demand is "
                                    f"{TREND_TEXT[trend]}.",
                     "caution": ""})
    return rows


def reskilling(cfg, staff, related, sc_id, market, skill_rows):
    """Reskilling rule for surplus staff (S3): skills with surplus staff, no project need in the company."""
    out = []
    needed = {r["skill"]: r for r in skill_rows if r["type"] == "project_need" and r["n_short"] > 0}
    for skill in cfg["scenario"][sc_id]["surplus_skills"]:
        trend = market["trend"].get(skill, "unclear")
        if not market.get("no_market") and trend == "rising":
            continue
        targets = [(needed[k]["priority_score"], k) for k in related.get(skill, set()) if k in needed]
        targets += [(needed[k]["priority_score"], k) for g in related.get(skill, set())
                    for k in related.get(g, set()) if k in needed and k != skill]
        people = staff[(staff.skill == skill) & (staff.level >= 2)].employee_id.nunique()
        if not people:
            continue
        best = max(targets) if targets else None
        out.append({"scenario": sc_id, "surplus_skill": skill, "headcount": people, "trend": trend,
                    "target_skill": best[1] if best else "", "target_priority_score": best[0] if best else None,
                    "caution": "unclear trend" if (trend == "unclear" and not market.get("no_market")) else "",
                    "explanation": (f"Reskill {people} {skill} staff to {best[1]} (the related skill with the highest "
                                    f"priority score, {best[0]:.2f}); demand for {skill} is {TREND_TEXT[trend]}.")
                    if best else f"No related skill currently needs staff for the {people} {skill} staff."})
    return out


# --------------------------------------------------------------------------- #
def run_all(cfg, staff, related, market):
    rows, resk = [], []
    for sc_id in cfg["scenario"]:
        r = scenario_recommendations(cfg, staff, related, sc_id, market)
        rows += r
        resk += reskilling(cfg, staff, related, sc_id, market, r)
    return rows, resk


def main():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    cfg, staff, related = load_company()
    staff.to_csv(data_path("results", "pbi_employee_skills.csv"), index=False, encoding="utf-8-sig")
    write_csv([{"scenario": k, "scenario_name": v["name"], "skill": n[0], "n_needed": n[1], "required_level": n[2],
                "needed_in_months": n[3]} for k, v in cfg["scenario"].items() for n in v["demand"]],
              data_path("results", "pbi_project_demand.csv"))

    market = load_market("main")
    main_rows, resk = run_all(cfg, staff, related, market)
    no_mkt_rows, resk_no_mkt = run_all(cfg, staff, related, NO_MARKET)

    # Value of market data: compare with and without it (section 3.7.3)
    no_mkt = {(r["scenario"], r["skill"]): r["recommendation"] for r in no_mkt_rows}
    value = [{"scenario": r["scenario"], "skill": r["skill"], "with_market": r["recommendation"],
              "without_market": no_mkt.get((r["scenario"], r["skill"]), ""),
              "changed": r["recommendation"] != no_mkt.get((r["scenario"], r["skill"]), "")}
             for r in main_rows if r["type"] == "project_need"]
    write_csv(value, data_path("results", "market_data_value.csv"))

    # Sensitivity (section 3.6.4, factors 1 to 5): change the market variant and the company parameters
    gap = pd.read_csv(data_path("results", "skill_gap.csv"), encoding="utf-8-sig")
    variants = [(f"market:{v}", cfg, load_market(v)) for v in gap.variant.unique() if v != "main"]
    for f in (0.8, 1.2):
        c = copy.deepcopy(cfg); c["training_cost_per_month"] = cfg["training_cost_per_month"] * f
        variants.append((f"company:training_cost×{f}", c, market))
    for f in (0.75, 1.5):
        c = copy.deepcopy(cfg)
        c["training_months_per_level"] = {k: (v * f if isinstance(v, (int, float)) else v)
                                          for k, v in cfg["training_months_per_level"].items()}
        variants.append((f"company:training_months×{f}", c, market))
    c = copy.deepcopy(cfg); c["training_time_share"] = cfg["training_time_share"] * 2
    variants.append(("company:training_time_share×2", c, market))
    c = copy.deepcopy(cfg); c["min_level_of_related_skill"] = 3
    variants.append(("company:min_related_level=3", c, market))
    for f in (1.15, 1.5):
        c = copy.deepcopy(cfg); c["tight_market_multiplier"]["cost"] = f
        variants.append((f"company:tight_cost_multiplier={f}", c, market))
    for name, ws in [("weight_internal", (0.5, 0.25, 0.25)), ("weight_tight", (0.25, 0.5, 0.25)),
                     ("weight_trend", (0.25, 0.25, 0.5))]:
        c = copy.deepcopy(cfg); c["priority_weights"] = dict(zip(["internal_gap", "tightness", "trend"], ws))
        variants.append((f"company:{name}", c, market))
    main_by_key = {(r["scenario"], r["skill"]): r for r in main_rows}
    sens, changed_under = [], defaultdict(list)
    for name, c, mk in variants:
        rr, _ = run_all(c, staff, related, mk)
        m = {(r["scenario"], r["skill"]): r for r in rr}
        common_keys = [k for k in main_by_key if k in m]
        changed = [k for k in common_keys if m[k]["recommendation"] != main_by_key[k]["recommendation"]]
        for k in changed:
            changed_under[k].append(name)
        for sc_id in cfg["scenario"]:
            ck = [k for k in common_keys if k[0] == sc_id]
            # Skills without a project (monitor / not a priority) depend on the trend only, so the stability of the
            # recommendations is measured on the skills the projects need.
            pk = [k for k in ck if main_by_key[k]["type"] == "project_need"]
            n_changed = sum(1 for k in changed if k in pk)
            a = pd.Series([main_by_key[k]["priority_score"] for k in ck]).rank()
            b = pd.Series([m[k]["priority_score"] for k in ck]).rank()
            sens.append({"variant": name, "scenario": sc_id, "n_skills": len(ck),
                         "n_project_skills": len(pk), "n_project_changed": n_changed,
                         "share_same_recommendation": round(1 - n_changed / max(1, len(pk)), 3),
                         "spearman_priority": round(a.corr(b), 3) if len(ck) > 2 else None,
                         "skills_changed": "; ".join(f"{k[1]}: {main_by_key[k]['recommendation']} to "
                                                     f"{m[k]['recommendation']}" for k in changed if k[0] == sc_id)})
    write_csv(sens, data_path("results", "pbi_recommendation_sensitivity.csv"))
    for r in main_rows:
        k = (r["scenario"], r["skill"])
        if changed_under.get(k):
            r["caution"] = "; ".join(x for x in [r["caution"],
                                                 "recommendation changes under: " + ", ".join(changed_under[k])] if x)

    columns = ["scenario", "scenario_name", "type", "skill", "category", "category_name", "n_needed",
               "required_level", "needed_in_months", "n_qualified", "n_short", "n_trained", "trainees", "n_hired",
               "training_months", "training_cost_per_person", "hiring_cost_per_person", "hiring_months", "tight",
               "trend", "recommendation", "rule", "priority_score", "caution", "explanation", "with_market"]
    write_csv([dict(r, with_market=True) for r in main_rows] + [dict(r, with_market=False) for r in no_mkt_rows],
              data_path("results", "pbi_recommendations.csv"), columns)
    write_csv([dict(r, with_market=True) for r in resk] + [dict(r, with_market=False) for r in resk_no_mkt],
              data_path("results", "pbi_reskilling.csv"))

    L = ["# Recommendation summary (simulated company, main market variant)", ""]
    for sc_id, v in cfg["scenario"].items():
        L += [f"## {sc_id}. {v['name']}", "",
              "| Skill | Short | Recommendation | Priority score | Without market data | Caution |",
              "|---|---|---|---|---|---|"]
        for r in sorted([r for r in main_rows if r["scenario"] == sc_id and r["type"] == "project_need"],
                        key=lambda r: -r["priority_score"]):
            L.append(f"| {r['skill']} | {r['n_short']}/{r['n_needed']} | {r['recommendation']} | "
                     f"{r['priority_score']:.2f} | {no_mkt.get((sc_id, r['skill']), '')} | {r['caution'][:80]} |")
        for c in [c for c in resk if c["scenario"] == sc_id]:
            L.append(f"\n- Reskilling: {c['explanation']}")
        L.append("")
    # A skill without supply data gets a two-case answer. That is a warning about missing data, not an effect of the index.
    supplied = {(r["scenario"], r["skill"]) for r in main_rows if r["type"] == "project_need" and r["tight"] != ""}
    by_index = sum(1 for g in value if g["changed"] and (g["scenario"], g["skill"]) in supplied)
    two_cases = sum(1 for g in value if g["changed"] and (g["scenario"], g["skill"]) not in supplied)
    L.append(f"The gap index changes the recommendation for {by_index} of the {len(supplied)} needs with supply data. "
             f"Of the {len(value) - len(supplied)} needs without supply data, {two_cases} get a two-case answer "
             f"(market tight or not tight).")
    open(data_path("results", "recommendation_summary.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
