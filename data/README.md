# Data

**English** | [Tiếng Việt](README.vi.md)

Only three files in this folder are published: this guide, its Vietnamese version and [`raw_index.csv`](raw_index.csv). The job posting text belongs to the job sites and the employers, so it is not published. The project publishes only the record index and aggregated results.

Every script reads the job posting data folder from the environment variable `KLTN_DATA`. The default is `data/job_postings_2026/`.

## Layout

```
data/
├── README.md
├── raw_index.csv                          Index of the 20,988 raw records: source, posting ID, URL,
│                                          posting date, collection time, tool
├── job_postings_2026/
│   ├── raw/                               Step 1: raw postings by source, one posting per line (JSONL)
│   ├── raw_csv/                           CSV copies of raw/ for quick viewing
│   ├── linkedin_browser_export/           LinkedIn postings saved from a browser, before conversion
│   ├── state/                             Queues, request logs and collection progress
│   ├── evidence/                          robots.txt of each site at collection time
│   ├── pilot_run/                         Pilot run of 13/12/2026 (4 sites)
│   ├── processed/                         Steps 2 and 3: cleaned 2026 IT postings, statistics, quality report
│   ├── evaluation/                        Step 4: dev_2026, test_2026 (locked), Label Studio files
│   ├── skills/
│   │   ├── predictions/<split>/           Steps 5 and 8: predictions of Qwen3-8B, PhoBERT and EXP01 to EXP07
│   │   ├── gold/                          Step 6: gold labels of the test set
│   │   ├── review/                        Step 7: new skill names and review decisions
│   │   ├── models/                        Trained PhoBERT models and ICAIN check scores
│   │   ├── skill_dictionary_v2.json       Skill dictionary after review
│   │   └── posting_skills_<config>.csv    Step 9: skills of each posting
│   ├── results/                           Steps 8 and 10 to 12: scores, skill gap, trends, recommendations
│   │   └── power_bi/                      Tables for Power BI, with data_dictionary.md
│   └── dashboard/                         Step 13: Power BI dashboard (.pbip project and .pbix file)
├── github_innovation_graph/               developers.csv, languages.csv, topics.csv (skill supply)
├── icain/                                 ICAIN benchmark: gold/, predictions/, it_subset.jsonl
└── backups/                               Copies made before large re-runs (local computer only)
```

Emails, phone numbers and contact lines are replaced in the posting text by `[EMAIL]`, `[TEL]` and `[CONTACT INFO WAS REMOVED]` before storage.

## Google Drive sync

Step 5 runs on Google Colab. The repository is mirrored at `MyDrive/KLTN/it-skill-gap-vn/` with the same folders. Drive keeps the full copy of the data and results:

| Path in the repository | Direction | Note |
|---|---|---|
| `src/`, `configs/`, `notebooks/`, `docs/`, `requirements*.txt` | Local to Drive | Code, configuration and documentation, same as GitHub |
| `data/icain/gold/` | Local to Drive | Training data for PhoBERT |
| `data/job_postings_2026/evaluation/` | Local to Drive | Development set and test set |
| `data/job_postings_2026/skills/predictions/` | Drive to local | Predictions written by Colab |
| `data/job_postings_2026/skills/models/` | Drive only | Trained PhoBERT models, a few hundred MB per seed |
| `models/pretrained/` | Same copy on both | Qwen3-8B (about 16.4 GB) and PhoBERT-base-v2 weights |
| `data/job_postings_2026/raw/` | Local to Drive (compressed) | Internal backup, not public. To join the 5 parts, see `HOW_TO_JOIN.md` |
| `data/job_postings_2026/processed/`, `results/`, `dashboard/` | Local to Drive | Clean data, result tables and the Power BI dashboard (`.pbix`) |
| `data/github_innovation_graph/`, `data/icain/it_subset.jsonl`, `data/icain/predictions/` | Local to Drive | On Drive they are in `data/job_postings_2026/input_data/`. Copy them to these paths before running steps 8 and 10 |

## Getting the data again

- **Job postings:** `raw_index.csv` gives the source, posting ID and URL of every record. Run step 1 again as described in [`docs/data_collection.md`](../docs/data_collection.md). Postings change over time, so some may no longer be online.
- **GitHub Innovation Graph:** download `developers.csv`, `languages.csv` and `topics.csv` from [github/innovationgraph](https://github.com/github/innovationgraph) into `github_innovation_graph/`.
- **ICAIN benchmark:** built from the public dataset [VietJobs](https://huggingface.co/datasets/dinhieufam/VietJobs).
