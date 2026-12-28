# IT Skill Gap Analysis from Vietnamese Job Postings

**An NLP-Based Skill Gap Analytics and Decision Support Framework for Recruitment and Workforce Training in Software Companies**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.12%2B-blue.svg)
![Status](https://img.shields.io/badge/Status-Research-informational.svg)

**English** | [Tiếng Việt](README.vi.md)

This repository contains the code of a master's thesis at the University of Economics Ho Chi Minh City (UEH), program in Information and Communication Design Technology (applied track, code 8340405). It uses Vietnamese IT job postings to answer one business question: for each skill a software company needs, should it **hire** new people or **train** its current staff?

---

## Contents

1. [Overview](#overview)
2. [Related publication](#related-publication)
3. [How to use this repository](#how-to-use-this-repository)
4. [Pipeline](#pipeline)
5. [Data sources](#data-sources)
6. [Repository structure](#repository-structure)
7. [Storage: GitHub, local computer and Google Drive](#storage-github-local-computer-and-google-drive)
8. [Documentation](#documentation)
9. [Key terms](#key-terms)
10. [Reproducibility](#reproducibility)
11. [Data ethics](#data-ethics)
12. [Contributing](#contributing)
13. [License](#license)
14. [Citation](#citation)

## Overview

Software companies often choose between hiring and training without data about the job market. This project builds that data from job postings, in five stages:

1. **Collect** IT job postings published in Vietnam in 2026 from ten job sites, sending requests slowly. Eight Vietnamese sites are read by the project's crawler, which follows `robots.txt`. Indeed and LinkedIn are collected with the JobSpy library.
2. **Clean** the postings: keep IT jobs, merge duplicates across sites, remove contact details, and use one name for each job level and each location.
3. **Extract skills** from each posting. The main method combines a skill dictionary, the large language model Qwen3-8B and filtering rules. It is compared with the PhoBERT model on a locked test set.
4. **Measure the skill gap**: demand comes from job postings, supply comes from the GitHub Innovation Graph. The analysis adds monthly trends, a same-period comparison with 2025 and a sensitivity analysis.
5. **Recommend** hiring or training for a simulated software outsourcing company in three scenarios, and show the results in a Power BI dashboard.

| Item | Value |
|---|---:|
| Raw job posting records | 20,988 |
| IT postings from 2026 after cleaning | 4,907 |
| Skills in the base dictionary (6 groups) | 202 |
| Development set | 1,486 postings |
| Locked test set | 100 postings |
| Extraction configurations compared | EXP01 to EXP07 |
| Business scenarios for recommendations | 3 |

## Related publication

The skill extraction part builds on a peer-reviewed paper co-authored by the thesis author:

> **Benchmarking IT Skill Extraction from Vietnamese Job Postings: A Comparative Study of Rule-Based, Large Language Models, and PhoBERT**  
> Q. H. Nguyen and Thi Thanh Hien Phung  
> International Conference on Artificial Intelligence and Networking (**ICAIN-2026**), 26 to 28 November 2026.  
> Organized by BITS Pilani, Dubai Campus (UAE), with the Indian Institute of Information Technology, Allahabad (India) and Universal Inovators (India).  
> Proceedings: Springer, Lecture Notes in Networks and Systems (to appear).

<p align="center">
  <a href="https://thanhhienphung.github.io/cv/assets/docs/ICAIN-2026-Certificate.pdf">
    <img src="docs/images/icain-2026-certificate.jpg" alt="ICAIN-2026 certificate of presentation for the paper Benchmarking IT Skill Extraction from Vietnamese Job Postings" width="640">
  </a>
  <br>
  <em>ICAIN-2026 certificate of presentation. Click the image to open the PDF.</em>
</p>

The paper built a test set of 286 labelled Vietnamese IT job postings and a dictionary of 202 skills, and compared three ways to find skills in a posting: rules with a dictionary, a large language model (Qwen3-8B) and a fine-tuned Vietnamese model (PhoBERT). This repository reuses that benchmark with the same model settings, then goes further: it applies the best method to 4,907 job postings from 2026 and turns the results into hiring and training decisions.

## How to use this repository

Follow these four steps in order. Each step links to a detailed guide.

### Step 1: install

**Requirements:** Python 3.12 or later. Every step runs on a normal computer except step 5, which needs a GPU (see Step 3 below).

```bash
git clone https://github.com/thanhhienphung/it-skill-gap-vn.git
cd it-skill-gap-vn
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux or macOS: source .venv/bin/activate
pip install -r requirements.txt
```

The pipeline needs no API keys. The job posting data is not in Git (see [Data ethics](#data-ethics)). [`data/README.md`](data/README.md) describes the expected data layout and how to collect the data again.

### Step 2: see where you are

```bash
python src/pipeline.py
```

This prints every step of the [pipeline](#pipeline) with its status: `DONE`, `ready`, `WAITING (manual)` or `inputs missing`. For a manual step it prints a hint about what to do.

### Step 3: run the steps

Run every command from the repository root.

| Steps | Where | How |
|---|---|---|
| 1 to 4: collect, clean, check, lock the test set | Your computer | [Data collection guide](docs/data_collection.md) |
| 5: skill extraction models (GPU) | Google Colab or Kaggle | [Colab guide](docs/run_on_colab.md), [Kaggle guide](docs/run_on_kaggle.md) |
| 6 to 13: labels, scores, skill gap, recommendations, dashboard | Your computer | [Analysis guide](docs/analysis.md) |

The most used commands:

```bash
python src/pipeline.py run clean                   # run one step by its code
python src/pipeline.py run auto                    # run every ready automatic step, stop at a manual step
python src/pipeline.py run lock_test_set --confirm # lock the test set (once)
```

### Step 4: read the results

| Output | File |
|---|---|
| Scores of EXP01 to EXP07 on the test set | `data/job_postings_2026/results/scores_test.md` |
| Skill gap summary | `data/job_postings_2026/results/skill_gap_summary.md` |
| Hiring and training recommendations | `data/job_postings_2026/results/recommendation_summary.md` |
| Power BI tables and data dictionary | `data/job_postings_2026/results/power_bi/` |
| Power BI dashboard (4 pages, in Vietnamese) | `data/job_postings_2026/dashboard/` |

Reports, table columns and code values are in English. Each Power BI table and its columns are listed in `results/power_bi/data_dictionary.md`.

**Optional settings**

| Environment variable | Purpose | Default |
|---|---|---|
| `KLTN_DATA` | Job posting data folder. Point it to a copy to test the pipeline safely | `data/job_postings_2026` |
| `KLTN_QWEN_DIR` | Qwen3-8B weights | `models/pretrained/Qwen3-8B` |
| `KLTN_PHOBERT_DIR` | PhoBERT-base-v2 weights | `models/pretrained/phobert-base-v2` |

## Pipeline

```mermaid
flowchart LR
    A[1 Collect<br/>10 sites] --> B[2 Clean and<br/>merge duplicates]
    B --> C[3 Quality<br/>check]
    C --> D[4 Lock the<br/>test set]
    D --> E1[5a Qwen3-8B]
    D --> E2[5b PhoBERT]
    E1 --> F[6 to 8 Gold labels,<br/>review, scores]
    E2 --> F
    F --> G[9 Extract skills<br/>from all postings]
    G --> H[10 Skill gap]
    H --> I[11 Recommendations]
    I --> J[12 Power BI tables]
    J --> K[13 Dashboard]
```

Each step has a short code for `python src/pipeline.py run <code>`:

| Step | Code | What it does | Main script | Runs |
|---|---|---|---|---|
| 1 | `collect` | Collect raw job postings | `collection/crawl.py`, `collection/jobspy_collect.py` | In the background, over days |
| 2 | `clean` | Merge sources, clean text, keep 2026 IT postings, merge duplicates | `processing/merge_clean.py` | Automatic |
| 3 | `quality_check` | Check data quality against fixed thresholds | `processing/quality_check.py` | Automatic |
| 4 | `lock_test_set` | Select and lock the test set of about 100 postings | `processing/split_dataset.py` | Once, with `--confirm` |
| 5a | `qwen` | Extract skills with Qwen3-8B (zero-shot) | `models/run_models.py` | GPU: [Colab](docs/run_on_colab.md) or [Kaggle](docs/run_on_kaggle.md) |
| 5b | `phobert` | Fine-tune PhoBERT and extract skills | `models/run_models.py` | GPU recommended: [Colab](docs/run_on_colab.md) |
| 6 | `annotate` | Review the suggested labels of the test set and build the gold labels | `analysis/evaluate.py` | Manual (Label Studio) |
| 7a | `review_list` | List new skill names found on the development set | `analysis/extract_skills.py` | Automatic |
| 7b | `review` | Mark each new skill name as correct or wrong | `skills/review/review_list.csv` | Manual |
| 8 | `evaluate` | Score EXP01 to EXP07 with bootstrap confidence intervals | `analysis/evaluate.py` | Automatic |
| 9 | `extract_all` | Extract skills from every posting | `analysis/extract_skills.py` | Automatic |
| 10 | `skill_gap` | Gap index, trends, same-period comparison, sensitivity | `analysis/skill_gap.py` | Automatic |
| 11 | `recommend` | Hiring or training recommendations for the simulated company | `analysis/recommend.py` | Automatic |
| 12 | `power_bi` | Power BI tables and data dictionary | `pipeline.py` | Automatic |
| 13 | `dashboard` | Power BI dashboard as a project file (PBIP) | `dashboard/build_dashboard.py` | Automatic |

Script paths are relative to `src/`.

## Data sources

Job postings were collected on 14/12/2026 and 15/12/2026 with two tools:

- **Project crawler** (`src/collection/crawl.py`, built with `requests` and `BeautifulSoup`). It reads the structured `JobPosting` data (schema.org) of each posting page. Queues come from job listings, sitemaps or a random sample of posting IDs.
- **[JobSpy](https://github.com/speedyapply/JobSpy) library** (`python-jobspy`, used in `src/collection/jobspy_collect.py`). It searches 37 IT keywords in English and Vietnamese, location Vietnam.

| Source | Tool | Queue | Raw records | 2026 IT postings after cleaning |
|---|---|---|---:|---:|
| [TopCV](https://www.topcv.vn) | Crawler | Random 8% of the posting IDs of the year | 1,362 | 659 |
| [CareerViet](https://careerviet.vn) | Crawler | Random 10% of the posting IDs of the year | 5,286 | 247 |
| [ITviec](https://itviec.com) | Crawler | Current job listings | 475 | 465 |
| [TopDev](https://topdev.vn) | Crawler | Current job listings | 1,954 | 123 |
| [VietnamWorks](https://www.vietnamworks.com) | Crawler | Sitemap filtered by IT job titles | 1,457 | 571 |
| [Glints](https://glints.com/vn) | Crawler | Sitemap filtered by IT job titles | 887 | 170 |
| [123job](https://123job.vn) | Crawler | Job listings | 547 | 240 |
| [CareerLink](https://www.careerlink.vn) | Crawler | Sitemap filtered by IT job titles | 29 | 0 |
| [Indeed](https://vn.indeed.com) | JobSpy | 37 keywords | 8,546 | 2,183 |
| [LinkedIn](https://www.linkedin.com/jobs) | JobSpy, plus 59 postings saved from a browser | 37 keywords | 445 | 249 |
| **Total** | | | **20,988** | **4,907** |

From the 20,988 raw records, the pipeline removes repeated posting IDs (20,985 left), keeps IT postings (5,176), keeps postings from 2026 (5,097), and removes postings without enough content and duplicates across sites. The result is **4,907 postings**. The file [`data/raw_index.csv`](data/raw_index.csv) lists every raw record (source, posting ID, URL, posting date, collection time and tool) without the posting text.

Other sources:

- **Skill supply:** [GitHub Innovation Graph](https://github.com/github/innovationgraph), number of developers in Vietnam by programming language and topic, first and second quarter of 2026.
- **ICAIN benchmark:** built from the public dataset [VietJobs](https://huggingface.co/datasets/dinhieufam/VietJobs). Its 2025 IT postings are also used for the same-period comparison.

Sites not used: JobsGO and Vieclam24h block automated access, and MyWork disallows all paths in `robots.txt`.

## Repository structure

```
it-skill-gap-vn/
├── README.md                     Project overview (English)
├── README.vi.md                  Project overview (Vietnamese)
├── LICENSE
├── CITATION.cff
├── requirements.txt              Libraries for the whole pipeline
├── requirements-gpu.txt          Extra libraries for step 5 (models)
├── configs/                      Skill dictionary, name normalisation, Label Studio setup,
│                                 GitHub mapping, related skills, simulated company
├── src/
│   ├── pipeline.py               Pipeline status and step runner
│   ├── common.py                 Shared paths, file input and output, data splits
│   ├── icain_utils.py            ICAIN benchmark utilities: dictionary matching, BIO tags, scoring
│   ├── collection/               Step 1: crawler, JobSpy, JobPosting parser, raw data index
│   ├── processing/               Steps 2 to 4: merge, clean, quality check, data split
│   ├── models/                   Step 5: Qwen3-8B and PhoBERT
│   ├── analysis/                 Steps 6 to 11: extraction, scoring, skill gap, recommendations
│   └── dashboard/                Step 13: Power BI dashboard
├── notebooks/
│   ├── step5a_qwen3_colab.ipynb  Step 5a on Google Colab
│   ├── step5b_phobert_colab.ipynb
│   │                             Step 5b on Google Colab
│   └── kaggle/                   Step 5a on Kaggle: bundle, notebook script, merge
├── docs/                         Detailed guides in English and Vietnamese (*.vi.md)
│   ├── data_collection.md        Steps 1 to 4
│   ├── models.md                 Steps 5a and 5b
│   ├── run_on_colab.md           Step 5 on Google Colab
│   ├── run_on_kaggle.md          Step 5a on Kaggle
│   ├── analysis.md               Steps 6 to 13
│   └── images/                   Figures used in the documentation
├── data/
│   ├── README.md                 Data layout and Google Drive sync
│   └── raw_index.csv             Index of the 20,988 raw records, without posting text
└── models/pretrained/            Model weights (not in Git)
```

## Storage: GitHub, local computer and Google Drive

The local computer and Google Drive keep **the same folder structure** as this repository. On Drive the repository is at `MyDrive/KLTN/it-skill-gap-vn/`.

| Content | GitHub | Local computer | Google Drive |
|---|---|---|---|
| `src/`, `configs/`, `notebooks/`, `docs/`, `requirements*.txt` | Yes | Yes (main copy) | Latest copy of GitHub |
| `data/raw_index.csv`, `data/README.md` | Yes | Yes | Yes |
| `data/job_postings_2026/raw/` (raw postings) | No | Yes | Yes, compressed, in 5 parts |
| `data/job_postings_2026/` (clean data, data splits, results) | No | Yes | Yes |
| `data/icain/` (ICAIN gold labels and predictions) | No | Yes | `gold/` here, the rest in `data/job_postings_2026/input_data/icain/` |
| `data/github_innovation_graph/` | No | Yes | Yes, in `data/job_postings_2026/input_data/` |
| `models/pretrained/` (Qwen3-8B and PhoBERT weights) | No | Yes | Yes |

- **The local computer** holds the main copy and runs every step except step 5.
- **Google Drive** holds the full copy: code, data, results and models. The Colab notebooks in step 5 also read and write there. Colab writes predictions to `data/job_postings_2026/skills/predictions/`, which are then copied back to the local computer.
- **GitHub** holds code, configuration, documentation and the raw data index. `.gitignore` excludes everything else.

## Documentation

| Guide | Steps | Vietnamese |
|---|---|---|
| [Data collection and preparation](docs/data_collection.md) | 1 to 4 | [Tiếng Việt](docs/data_collection.vi.md) |
| [Skill extraction models](docs/models.md) | 5a and 5b | [Tiếng Việt](docs/models.vi.md) |
| [Run step 5 on Google Colab](docs/run_on_colab.md) | 5a and 5b | [Tiếng Việt](docs/run_on_colab.vi.md) |
| [Run step 5a on Kaggle](docs/run_on_kaggle.md) | 5a | [Tiếng Việt](docs/run_on_kaggle.vi.md) |
| [Scoring, skill gap and recommendations](docs/analysis.md) | 6 to 13 | [Tiếng Việt](docs/analysis.vi.md) |
| [Data layout and Google Drive sync](data/README.md) | All | [Tiếng Việt](data/README.vi.md) |

## Key terms

| Term | Meaning in this project |
|---|---|
| Demand | Share of 2026 IT job postings that mention a skill |
| Supply | Share of GitHub developers in Vietnam who use a language or topic (GitHub Innovation Graph) |
| Skill gap index | Demand share minus supply share. A skill is **tight** when it is in the top 25% of the index and the index is positive |
| Development set | IT postings from January to August 2026. The skill dictionary and rules are changed only based on this set |
| Test set | 100 postings from September to December 2026, locked with a SHA-256 hash and used once for the final scores |
| Configuration (EXP01 to EXP07) | One way to extract skills, from dictionary only (EXP01) to the full hybrid method (EXP07) |
| ICAIN benchmark | 286 labelled Vietnamese postings and the 202 skill dictionary from the ICAIN 2026 paper |
| Simulated company | A fictional outsourcing company with 78 employees. All costs and times are assumptions |
| Gold labels | The correct skills in each test posting. The author reads each posting, checks the suggested labels and sets the final answer. The suggestions come from a language model that is not one of the tested models. A second person makes a separate list to measure agreement |
| Zero-shot | The model gets only instructions and no training examples |
| Fine-tuning | Extra training of a ready-made model on labelled examples for one task |
| F1 score | One number from 0 to 1 that combines how many found skills are correct (precision) and how many correct skills are found (recall). Higher is better |
| Bootstrap confidence interval | A range for a score, made by scoring many random resamples of the test set. It shows how much the score could change by chance |
| Sensitivity analysis | Running the gap analysis again with other settings to check that the main result does not change |
| Seed | A fixed number for random steps, so every run gives the same result |

## Reproducibility

- **Fixed models:** Qwen3-8B at revision `b968826d9c46dd6066d109eabc6255188de91218`, 4-bit NF4, `temperature = 0`, thinking mode off, at most 1,024 output tokens. This matches the ICAIN paper so that results are comparable.
- **PhoBERT:** 8 epochs, learning rate 3e-5, batch size 16, maximum length 256 tokens, 5 seeds `[42, 13, 123, 7, 2024]`, plus a sliding window mode for long postings.
- **Time-based split:** the development set has postings from January to August 2026. The test set has 100 postings from September to December 2026. The test set is locked with a SHA-256 hash and used only for the final scores. The dictionary and rules are changed only based on the development set.
- **Fixed random seeds:** every sampling step uses a seed set in the code (seed 2026 for the test set, the bootstrap and the simulated company).
- **Statistics:** 95% confidence intervals from 1,000 bootstrap samples. Pairs of configurations are compared on the same bootstrap samples.
- **Resumable runs:** every model command can be stopped and run again. Postings with a prediction and trained seeds are skipped.

## Data ethics

- Only public job postings are collected. For the eight Vietnamese sites, the crawler reads and follows `robots.txt`, uses one thread with randomised pauses between requests, and states its research purpose in the User-Agent. It does not bypass anti-bot protection.
- Indeed and LinkedIn postings are collected with the JobSpy library, without the `robots.txt` check above. LinkedIn's terms do not allow automated collection. This is a known limitation of the data. Removing the LinkedIn postings (249 of 4,907) leaves 11 of the 13 tight skills unchanged. Two skills close to the threshold swap places.
- Emails, phone numbers and contact lines of recruiters are removed **before storage**. Contact names are not stored.
- The text of the job postings is not published in this repository. Only the record index and aggregated results are published.
- The company in the recommendations is simulated. All cost and time figures in `configs/simulated_company.json` are assumptions.

## Contributing

Problem reports, questions and fixes are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the steps and rules, [SECURITY.md](SECURITY.md) to report a security or privacy problem, and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## License

The code is released under the [MIT License](LICENSE). You may use, copy, modify, merge, publish, distribute, sublicense and sell copies of the software, provided that the copyright notice and the license text are kept in all copies or substantial portions of the software. The software is provided "as is", without warranty of any kind.

The MIT License covers only the code, configuration and documentation in this repository. Data, models and third-party libraries keep their own terms:

- [VietJobs](https://huggingface.co/datasets/dinhieufam/VietJobs) dataset (MIT License), the source of the ICAIN benchmark.
- [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) and [PhoBERT-base-v2](https://huggingface.co/vinai/phobert-base-v2) models.
- [JobSpy](https://github.com/speedyapply/JobSpy) library and [GitHub Innovation Graph](https://github.com/github/innovationgraph) data.
- Job posting content belongs to the job sites and the employers.

## Citation

If you use this code in your research, please cite the thesis:

```bibtex
@mastersthesis{phung2027skillgap,
  author = {Phùng Thị Thanh Hiền},
  title  = {Ứng dụng xử lý ngôn ngữ tự nhiên và phân tích khoảng cách kỹ năng công nghệ thông tin
            nhằm hỗ trợ ra quyết định tuyển dụng và đào tạo tại doanh nghiệp phần mềm},
  school = {University of Economics Ho Chi Minh City (UEH)},
  type   = {Master's thesis},
  year   = {2027}
}
```

For the skill extraction benchmark, please also cite the paper:

```bibtex
@inproceedings{phung2026benchmarking,
  author    = {Nguyen, Q. H. and Phung, Thi Thanh Hien},
  title     = {Benchmarking IT Skill Extraction from Vietnamese Job Postings: A Comparative Study of Rule-Based, Large Language Models, and PhoBERT},
  booktitle = {International Conference on Artificial Intelligence and Networking (ICAIN-2026)},
  series    = {Lecture Notes in Networks and Systems},
  publisher = {Springer},
  note      = {To appear},
  address   = {BITS Pilani, Dubai Campus, UAE},
  month     = nov,
  year      = {2026}
}
```

Machine-readable citation metadata is in [`CITATION.cff`](CITATION.cff).
