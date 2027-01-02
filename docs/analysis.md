# Scoring, skill gap and recommendations (steps 6 to 13)

**English** | [Tiếng Việt](analysis.vi.md)

This guide covers what happens after the models of step 5 have run: gold labels, review of new skill names, scoring, skill extraction for every posting, the skill gap analysis, the recommendations and the Power BI tables. Steps 1 to 4 are in [`data_collection.md`](data_collection.md), and steps 5a and 5b in [`models.md`](models.md). Run every command from the repository root.

Outputs are written to the data folder `KLTN_DATA` (default `data/job_postings_2026/`). `skills/` holds predictions, gold labels, the review list and the skills of each posting. `results/` holds the scores, the analysis tables and short summaries in Markdown.

## Scripts

| File | Purpose |
|---|---|
| `src/analysis/extract_skills.py` | Build configurations EXP01 to EXP07, list new skill names for review, apply a configuration to every posting |
| `src/analysis/evaluate.py` | Build gold labels from Label Studio, optionally measure agreement between two annotators, score configurations with bootstrap confidence intervals |
| `src/analysis/skill_gap.py` | Demand, GitHub supply, gap index, trends, same-period comparison, sensitivity analysis |
| `src/analysis/recommend.py` | Hiring or training recommendations for the simulated company in three scenarios |
| `src/analysis/extra_checks.py` | Optional checks on the recommendations and the trends. The main results do not change |
| `src/dashboard/dashboard_tables.py` | Vietnamese display tables for the dashboard |
| `src/dashboard/build_dashboard.py` | Data model and four report pages of the Power BI dashboard |
| `src/pipeline.py` | Step status, step runner and Power BI export |

## Extraction configurations

| Configuration | Description |
|---|---|
| EXP01 | Base dictionary only (202 skills of the ICAIN benchmark) |
| EXP02 | Qwen3-8B only |
| EXP03 | PhoBERT only |
| EXP04 | Dictionary plus every skill outside the dictionary returned by Qwen3-8B |
| EXP05 | EXP04 without skills that do not appear word for word in the posting |
| EXP06 | EXP05 plus the review results (updated dictionary and block list). Names not yet reviewed are kept and flagged |
| EXP06b | EXP06 without the names not yet reviewed |
| EXP07 | EXP06 plus four extra rules for the AI and data group |

The **main configuration** is the one used for the skill gap, the recommendations and Power BI (steps 9 to 13). It is set by `MAIN_CONFIG` in `src/common.py` and is **EXP06**: on the test set, EXP07 does not score higher than EXP06, so the simpler configuration is kept.

## Steps

| Step | Code | Command | Runs | Main output |
|---|---|---|---|---|
| 6 | `annotate` | Review suggested labels in Label Studio, then `evaluate.py gold --final` | Manual | `skills/gold/gold_2026.jsonl` |
| 7a | `review_list` | `extract_skills.py review-list` | Automatic | `skills/review/review_list.csv` |
| 7b | `review` | Fill column `decision` in the review list | Manual | Reviewed list |
| 8 | `evaluate` | `extract_skills.py build --split test`, then `evaluate.py score --split test` | Automatic | `results/scores_test.md`, `results/config_comparison_test.csv` |
| 9 | `extract_all` | `extract_skills.py apply --config EXP06` (main configuration) and `--config EXP01` | Automatic | `skills/posting_skills_<config>.csv` |
| 10 | `skill_gap` | `skill_gap.py` | Automatic | `results/skill_gap.csv`, `trends.csv`, `monthly_trends.csv`, `same_period_comparison.csv`, `gap_sensitivity.csv` |
| 11 | `recommend` | `recommend.py` | Automatic | `results/pbi_recommendations.csv` and the other `pbi_*.csv` tables |
| 12 | `power_bi` | `pipeline.py run power_bi` | Automatic | `results/power_bi/` with `data_dictionary.md` |
| 13 | `dashboard` | `build_dashboard.py` | Automatic | `dashboard/skill_gap_dashboard.pbip` |

Script paths are relative to `src/`. The automatic steps can also be run with `python src/pipeline.py run <code>`, or all together with `python src/pipeline.py run auto`.

## Step 6: gold labels

The gold labels follow the ICAIN annotation guideline: a skill is marked only when the posting names it, with the exact words of the posting and one of the six skill groups. Suggested labels come from a language model that is not one of the tested models. The author reads every posting, checks the suggestions and sets the final labels.

1. Write suggested labels for each test posting into `evaluation/suggestions/`, then build the Label Studio file with the suggestions filled in:

   ```bash
   python src/processing/suggested_labels.py
   ```

   This writes `evaluation/label_studio_tasks_with_suggestions.json`. Open it in Label Studio (interface in `configs/labelstudio_config.xml`).
2. Review every posting in two passes: check each suggested skill against the guideline, then add, fix or remove labels.
3. Export the final labels and build the gold file:

   ```bash
   python src/analysis/evaluate.py gold --final final.json
   ```

   This writes `skills/gold/gold_2026.jsonl` (100 postings, 1,244 labelled skills). The test set is then locked and used only for the final scoring.

If a second person labels the same postings without suggestions, `python src/analysis/evaluate.py gold --annotator1 a.json --annotator2 b.json` measures their agreement and lists every difference in `skills/gold/disagreements.csv`.

## Step 7: review new skill names

```bash
python src/analysis/extract_skills.py review-list
```

The list holds the skill names that Qwen3-8B found outside the dictionary, **on the development set only**. For each name, fill column `decision` with `correct` (add to the dictionary) or `wrong` (block). The canonical name and the category can be corrected in `corrected_canonical` and `corrected_category`. The test set is never used to review names, write rules or edit the dictionary.

## Step 8: scoring

```bash
python src/analysis/extract_skills.py build --split test
python src/analysis/evaluate.py score --split test --bootstrap 1000
```

Each configuration gets precision, recall, micro-F1 and macro-F1 with 95% confidence intervals from 1,000 bootstrap samples. Pairs of configurations are compared on the same bootstrap samples. `--provisional` scores against the unreviewed suggested labels instead. Its output files get the suffix `_provisional` and are not reported.

**Names that look like ordinary words.** The ICAIN matcher reads the "c" of the Vietnamese word "các" as the language C, "khoa học máy tính" (computer science) as Machine Learning and "assembly line" as the Assembly language. `src/analysis/name_matching.py` adds checks for these names. Option `--matching` selects the matcher:

| `--matching` | Used for | Result |
|---|---|---|
| `icain` (default of `build`) | Comparison of EXP01 to EXP07, reproduction of the ICAIN paper | `results/scores_test.md` |
| `checked` (default of `apply`) | Skill gap, recommendations, Power BI | `results/scores_test_checked.md` |

```bash
python src/analysis/extract_skills.py build --split test --matching checked
python src/analysis/evaluate.py score --split test --matching checked
```

Micro-F1 of EXP06 rises from 0.755 to 0.786, and EXP01 on the 286 ICAIN postings from 0.818 to 0.857. The rules were written on the development set, after the first scoring.

**Check against the ICAIN paper:**

```bash
python src/analysis/extract_skills.py build --split icain
python src/analysis/evaluate.py score --split icain
```

EXP01 gives the same micro-F1 as the paper (0.818). This check needs `data/icain/gold/` and `data/icain/predictions/`, which are not in the repository.

## Step 10: skill gap

- **Demand:** share of 2026 IT postings that mention each skill, extracted with the main configuration (EXP06, `--matching checked`). Qwen3-8B has not been run on every posting, so this step uses only the dictionary updated after the review.
- **Supply:** share of GitHub developers in Vietnam who use each language or topic, from the GitHub Innovation Graph (first and second quarter of 2026). 50 of the 202 dictionary skills can be matched to GitHub (29 languages and 21 topics, see `configs/github_skill_mapping.csv`).
- **Gap index:** demand share minus supply share, computed separately for languages and topics. A skill is **tight** when it is in the top 25% of the index and the index is positive.
- **Trend:** second half of 2026 compared with the first half, with a 95% bootstrap confidence interval. Most first-half postings come from CareerViet and most second-half postings from TopCV, so the difference is computed inside each site and then averaged with Mantel-Haenszel weights. Skills with at least 30 postings are tested with the Cochran-Mantel-Haenszel test, and the p-values are adjusted with the Benjamini-Hochberg method because many skills are tested at once. A skill is rising or falling only when the adjusted p-value is at most 5%. In 2026 no skill passes this test.
- **Same-period comparison:** TopCV postings of July to October 2026 compared with the 2025 IT postings of VietJobs (`data/icain/it_subset.jsonl`). The 2026 postings list more skills each, so the comparison uses the share of each skill among all skill mentions, and only the skills of the original dictionary. The same Benjamini-Hochberg rule applies.
- **Sensitivity:** the tight label is recomputed with other gap formulas, thresholds, sources and configurations.

## Step 11: recommendations

For each skill a scenario needs, the simulated company compares the number of qualified employees with the number needed, then applies the first rule that fits:

| Rule | Situation | Recommendation |
|---|---|---|
| R1 | Enough employees at the required level | Sufficient staff |
| R2 | Training is in time, and it is cheaper than hiring or hiring is not in time | Train (plus hire if not enough people can be trained) |
| R3 | Training is in time but not cheaper | Hire |
| R4 | Training is not in time | Hire + long-term training |
| R5 | Nobody is available to be trained up, the market is not tight | Hire |
| R6 | Nobody is available to be trained up, the market is tight | Hire early |
| R7 | No project needs the skill yet, demand is rising | Monitor |
| R8 | No project needs the skill yet, demand is flat or falling | Not a priority |
| R9 | Added to R2, R4, R5 or R6 when people must be hired and hiring takes longer than the deadline | Outsource + hire |

Training cost is the course fee plus 25% of the monthly salary, for the working hours spent on learning. A person can be retrained from a related skill only from level 4 in that skill.

The priority score gives equal weight (one third each) to the internal shortage, market tightness and trend. Skills without supply data are evaluated as both tight and not tight. If the two results differ, the row is marked in column `caution`.

One person is trained for one skill only per scenario. Skills with a higher priority score choose first. On a tie, the skill needed earlier goes first, then the order in `configs/simulated_company.json`. In `pbi_recommendation_sensitivity.csv`, `share_same_recommendation` counts only the skills the projects need (`n_project_skills`). The Spearman correlation uses all listed skills (`n_skills`).

The three scenarios are:

| Code | Scenario |
|---|---|
| S1 | Launch an AI/data practice: a new client needs an AI and data team in 6 months |
| S2 | Urgent cloud migration: cloud and DevOps skills are needed in 2 to 3 months |
| S3 | Declining demand for legacy technology: .NET and PHP staff are in surplus while new web projects exceed the Java and Frontend teams |

## Extra checks (optional)

These checks show how far the main results can be trusted. They read the outputs of steps 8 to 11 and do not change them.

```bash
python src/analysis/extra_checks.py
```

| Output in `results/` | Question it answers |
|---|---|
| `extra_training_wage.csv` | Do the recommendations change when a larger share of working time is spent on study? The main results use 25% |
| `extra_hiring_deadline.csv` | For which skills does hiring take longer than the project deadline? |
| `extra_market_effect.csv` | Why does market data change a recommendation: missing supply data, the trend label or the tight label? |
| `extra_trend_by_source.csv` | Are the 2026 trends still there when each job site is compared with itself? |
| `extra_2025_2026_mentions.csv` | How much of the growth from 2025 to 2026 comes from postings that list more skills? |
| `extra_weighting.csv` | Do the scores and tight labels change with other weights for job sites and companies? |

The wages are assumptions, set in `configs/simulated_company.json`.

## Step 12: Power BI tables

```bash
python src/pipeline.py run power_bi
```

The tables in `results/power_bi/` are ready to load into Power BI. `data_dictionary.md` in the same folder lists every table and column.

## Step 13: Power BI dashboard

```bash
python src/pipeline.py run dashboard
```

This writes a Power BI Project to `data/job_postings_2026/dashboard/`. It needs Power BI Desktop (free, Windows).

1. Open `skill_gap_dashboard.pbip` and select **Refresh now**.
2. Select **File > Save as** and choose the type `.pbix`. This single file holds the data and opens on any computer with Power BI Desktop.

| Page | Question it answers |
|---|---|
| 1. Thị trường | Which skills does the market ask for, and which are rising? |
| 2. Khoảng cách cung cầu | Which skills are hard to hire? Threshold of 20%, 25% or 33% |
| 3. Năng lực nội bộ | Does the simulated company have enough people for its projects? |
| 4. Khuyến nghị | Hire or train, and why? Select a row to read the explanation |

Python computes every figure in steps 9 to 12. The dashboard only filters, counts and displays them. Each run writes the report again, so change the layout in `build_dashboard.py`. The script does not change the `.pbix` file: save it again after each run. Power BI ignores letter case, so "Draw.io" and "draw.io" are one skill in the dashboard (1,002 skills instead of 1,003).

## Configuration files

| File | Content |
|---|---|
| `configs/skills_taxonomy.json` | Dictionary of 202 skills in 6 groups, from the ICAIN benchmark |
| `configs/normalization_map.json` | Map from other spellings to the canonical skill name |
| `configs/labelstudio_config.xml` | Label Studio labelling interface |
| `configs/github_skill_mapping.csv` | Match between dictionary skills and GitHub languages or topics |
| `configs/related_skills.csv` | 67 pairs of related skills, used for retraining between skills |
| `configs/simulated_company.json` | Simulated company of 78 employees: teams, costs, times, three scenarios. **All figures are assumptions** |
| `configs/simulated_employees.csv` | Skills and level of each employee, generated once with seed 2026. Delete the file to generate it again after editing `simulated_company.json` |
