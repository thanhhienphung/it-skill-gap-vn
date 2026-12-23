# Data collection and preparation (steps 1 to 4)

**English** | [Tiếng Việt](data_collection.vi.md)

This guide covers how job postings are collected, cleaned, checked and split. Steps 5a and 5b are in [`models.md`](models.md), and steps 6 to 12 in [`analysis.md`](analysis.md). Run every command from the repository root.

## Scripts

| File | Purpose |
|---|---|
| `src/pipeline.py` | Show the status of every step and run steps by code |
| `src/collection/crawl.py` | Crawler for TopCV, CareerViet, ITviec, TopDev, CareerLink, VietnamWorks, Glints and 123job |
| `src/collection/jobposting.py` | Read the structured `JobPosting` data of a posting page and remove contact details before storage |
| `src/collection/jobspy_collect.py` | Collect Indeed and LinkedIn postings with the JobSpy library |
| `src/collection/sitemap_it_queue.py` | Keep only IT postings in a queue built from a sitemap |
| `src/collection/linkedin_convert.py` | Convert LinkedIn postings saved from a browser into the common format |
| `src/collection/build_raw_index.py` | Build the public index `data/raw_index.csv`, without posting text |
| `src/processing/merge_clean.py` | Merge every source, clean text, keep 2026 IT postings, merge duplicates, write statistics |
| `src/processing/quality_check.py` | Check data quality against fixed thresholds (pass or fail) |
| `src/processing/split_dataset.py` | Split the development set and the test set by time, lock the test set, write Label Studio tasks |
| `src/processing/suggested_labels.py` | Add suggested labels to the Label Studio tasks for review |

## Outputs

All paths are inside the data folder `KLTN_DATA` (default `data/job_postings_2026`). Point `KLTN_DATA` to a copy to test the pipeline without touching the main data.

| Step | Code | Runs | Main output |
|---|---|---|---|
| 1. Collect | `collect` | In the background | `raw/<site>.jsonl`, `raw_csv/<site>.csv` |
| 2. Merge and clean | `clean` | Automatic | `processed/it_postings_2026.jsonl`, `.csv`, `statistics.md` |
| 3. Quality check | `quality_check` | Automatic | `processed/quality_report.md` |
| 4. Lock the test set | `lock_test_set` | Once, with `--confirm` | `evaluation/dev_2026.jsonl`, `test_2026.jsonl`, `test_set_lock.txt` |

```bash
python src/pipeline.py                              # status of every step
python src/pipeline.py run clean                    # run one step
python src/pipeline.py run lock_test_set --confirm  # lock the test set (once, after step 3 passes)
```

## Step 1: Collect

Every `run` command can be resumed. If it stops, run the same command again to continue.

**1.1 Save `robots.txt` as evidence**

```bash
python src/collection/crawl.py robots
```

**1.2 Build the queue of postings**

TopCV and CareerViet are sampled at random over the posting IDs of the year. The other sites use job listings or sitemaps.

```bash
python src/collection/crawl.py sample  --site topcv      --id-min 1975000    --id-max 2345000    --rate 0.08
python src/collection/crawl.py sample  --site careerviet --id-min 0x35C64000 --id-max 0x35C90800 --rate 0.10
python src/collection/crawl.py listing --site itviec
python src/collection/crawl.py listing --site topdev
python src/collection/crawl.py listing --site careerlink --rate 0.15
python src/collection/crawl.py listing --site vietnamworks
python src/collection/crawl.py listing --site glints
python src/collection/crawl.py listing --site 123job
```

The sitemaps of VietnamWorks, Glints and CareerLink list jobs of every field, so their queues are filtered by job title with `sitemap_it_queue.py`. The full queues are kept in `state/full_queues/`.

**1.3 Download the postings**

Each site is a separate server, so several sites can run at the same time in separate terminals:

```bash
python src/collection/crawl.py run --site topcv --delay 12
python src/collection/crawl.py run --site careerviet
python src/collection/crawl.py run --site itviec
# same for topdev, careerlink, vietnamworks, glints and 123job
```

Options: `--only-night` runs only from 22:00 to 06:00, and `--hours 8` stops after 8 hours. `python src/collection/crawl.py status` shows progress and `python src/collection/crawl.py export` writes CSV copies.

**1.4 Indeed and LinkedIn with JobSpy**

```bash
python src/collection/jobspy_collect.py --site indeed
python src/collection/jobspy_collect.py --site linkedin
```

The script searches 37 IT keywords (English and Vietnamese) in Vietnam, skips postings it already has, pauses 5 to 8 seconds before each posting page and 10 to 20 seconds between result pages. Finished keywords are listed in `state/jobspy_<site>_done.txt`. In addition, 59 LinkedIn postings were saved from a browser and converted with `linkedin_convert.py`. Their posting dates are estimated from relative times such as "5 days ago".

**1.5 Raw data index**

```bash
python src/collection/build_raw_index.py
```

This writes `data/raw_index.csv` with one line per raw record: source, posting ID, URL, posting date, collection time and tool (`crawler`, `jobspy` or `browser_export`). This file is published instead of the posting text.

### Collection rules

- `crawl.py` (eight Vietnamese sites) reads `robots.txt` and skips every disallowed path. `jobspy_collect.py` (Indeed, LinkedIn) has no such check.
- Use one thread. Wait 4 seconds between requests (7 seconds for TopCV) plus a random extra delay. Wait and retry on HTTP 429.
- `crawl.py` states its research purpose in the User-Agent.
- Remove emails, phone numbers and contact lines **before storage**. Contact names are not stored.
- Log every request in `state/log_<site>.csv`.
- Do not bypass anti-bot protection. Sites that block automated access (JobsGO, Vieclam24h) or disallow all paths in `robots.txt` (MyWork) are not used.

## Step 2: Merge and clean

```bash
python src/pipeline.py run clean
```

- Merge all sources, including the two LinkedIn collections.
- Remove HTML tags, HTML entities and invisible characters. Normalise Unicode and whitespace.
- Mask remaining emails and phone numbers without masking other numbers such as posting IDs or company sizes.
- Cut the benefits section. Add the columns `seniority_std` (Intern/Fresher, Junior, Middle, Senior, Lead/Manager, Unknown) and `province` (Ho Chi Minh City, Hanoi, Da Nang, Multiple locations, Remote, Other province, Unknown).
- Keep IT postings, assign the posting month, keep 2026, drop very short postings and merge duplicates across sites.

On TopCV the posting date can be the date a posting was refreshed, so the month is estimated from the posting ID (column `estimated_month`). The original date stays in column `posted_date`. TopDev only shows the last update date, so its postings are treated as active at collection time.

## Step 3: Quality check

The thresholds are at the top of `src/processing/quality_check.py`:

- At least 3,000 IT postings from 2026.
- TopCV plus CareerViet: at least 30 postings in each month from January to June. TopCV: at least 30 postings in each month from July to October (for the same-period comparison).
- Enough postings from September to December, from at least 3 sources, for the test set. At least 400 postings in the development set.
- No contact details, HTML tags or repeated posting IDs left.

The test set can be locked only when all of its conditions pass.

## Step 4: Split the data and lock the test set

```bash
python src/pipeline.py run lock_test_set --confirm
```

- **Development set:** every IT posting from January to August 2026, except test set postings. The dictionary and rules are changed only based on this set.
- **Test set:** 100 postings from September to December 2026, sampled at random (seed 2026) and spread evenly across sources and months.
- After selection, the list of posting IDs is locked with a SHA-256 hash in `evaluation/test_set_lock.txt`, and the script refuses to select again.
