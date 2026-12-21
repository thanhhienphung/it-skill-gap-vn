# Run step 5a on Kaggle

**English** | [Tiếng Việt](run_on_kaggle.vi.md)

[Kaggle Notebooks](https://www.kaggle.com/code) give about 30 GPU hours per week, up to 12 hours per session. This is a good place to run Qwen3-8B (step 5a) when Google Colab gives no GPU. The result is the same as on Colab: the same model, revision and settings.

This guide covers step 5a only. For step 5b (PhoBERT), use [Google Colab](run_on_colab.md) or a computer with PyTorch.

## What you need

| Item | Details |
|---|---|
| Kaggle account | Phone number verified in **Settings**. Without it, Kaggle gives no GPU and no Internet |
| Kaggle CLI | `pip install kaggle`, then sign in with `kaggle auth login` or an API token in `~/.kaggle/kaggle.json` |
| Steps 1 to 4 done | The test set is locked: `data/job_postings_2026/evaluation/test_set_lock.txt` exists |

You do not need to upload model weights. The notebook downloads Qwen3-8B from Hugging Face at the fixed revision.

## How it works

```mermaid
flowchart LR
    A[Your computer] -->|1 build bundle| B[Private Kaggle dataset]
    B --> C[Kaggle notebook<br/>T4 GPU]
    C -->|2 predictions| D[Notebook output]
    D -->|3 download and merge| A
```

The scripts are in [`notebooks/kaggle/`](../notebooks/kaggle/):

| File | What it does | Where it runs |
|---|---|---|
| `build_bundle.py` | Packs the code, settings and data splits into `bundle.zip` | Your computer |
| `run_step5a.py` | Runs Qwen3-8B and saves the predictions as notebook output | Kaggle |
| `kernel-metadata.json` | Notebook settings: GPU, Internet, private, dataset | Kaggle CLI |
| `merge_predictions.py` | Adds the downloaded predictions to your local folder | Your computer |

Run every command from the repository root. Replace `<username>` with your Kaggle username.

## Step 1: build and upload the bundle

```bash
python notebooks/kaggle/build_bundle.py kaggle_bundle <username>
```

This writes `kaggle_bundle/bundle.zip` and `kaggle_bundle/dataset-metadata.json`. The bundle has no model weights, no gold labels and no raw data. It includes existing Qwen predictions, so a new run skips postings that are already done.

Upload it as a **private** dataset:

```bash
kaggle datasets create -p kaggle_bundle -r zip                       # first time
kaggle datasets version -p kaggle_bundle -r zip -m "Update bundle"  # later times
```

The bundle contains job posting text, so keep the dataset private.

## Step 2: start the notebook

1. Copy `notebooks/kaggle/run_step5a.py` and `notebooks/kaggle/kernel-metadata.json` to a new folder, for example `kaggle_kernel/`.
2. In `kernel-metadata.json`, replace `<username>` in both places.
3. In `run_step5a.py`, set `SPLIT` to `"test"` (100 postings) or `"dev"` (1,486 postings).
4. Push and start the notebook:

```bash
kaggle kernels push -p kaggle_kernel --accelerator NvidiaTeslaT4
kaggle kernels status <username>/kltn-step5a-qwen
```

The status changes from `QUEUED` to `RUNNING` and then `COMPLETE`. You can also follow the log on the notebook page on kaggle.com.

**Important:** Kaggle saves the output only when the script ends by itself. Do not cancel a running session, or the finished postings of that session are lost. The script stops by itself after `MAX_HOURS` (11.5 hours), before the 12-hour limit.

## Step 3: download and merge the results

```bash
kaggle kernels output <username>/kltn-step5a-qwen -p kaggle_output
python notebooks/kaggle/merge_predictions.py kaggle_output/predictions/dev data/job_postings_2026/skills/predictions/dev
python src/models/run_models.py check --model qwen
```

Use `test` instead of `dev` in the paths if you ran the test set. The merge keeps the predictions you already have, adds only new postings and saves a backup copy (`*.bak_<time>`) first. The check shows how many postings have a prediction.

## Step 4: repeat until every posting is done

The development set needs about 17 to 25 GPU hours, so it takes two or three sessions. Before each new session, run step 1 again with `kaggle datasets version`, so the bundle has the latest predictions. Then run steps 2 and 3 again.

When the check shows every posting as done, run `python src/pipeline.py` and continue with step 6 in [analysis.md](analysis.md).

## Tips

- Run only one place at a time for the same split. Two runs that write the same `qwen.jsonl` can overwrite each other.
- The notebook uses one GPU even when Kaggle gives two. A 4-bit model split over two T4 cards is slower.
- Delete `kaggle_bundle/`, `kaggle_kernel/` and `kaggle_output/` when you finish. You can also delete the private dataset on kaggle.com.
