# Run step 5 on Google Colab

**English** | [Tiếng Việt](run_on_colab.vi.md)

Step 5 runs the two skill extraction models. Qwen3-8B (step 5a) needs a GPU, and Google Colab gives a free one. This guide shows how to run steps 5a and 5b on Colab from start to end. All other steps run on your own computer.

## What you need

| Item | Details |
|---|---|
| Google account | With about 20 GB free on Google Drive for the model weights (Qwen3-8B is about 16 GB) |
| Steps 1 to 4 done | The test set is locked: `data/job_postings_2026/evaluation/test_set_lock.txt` exists |
| Model weights | [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) (revision `b968826d9c46dd6066d109eabc6255188de91218`) and [PhoBERT-base-v2](https://huggingface.co/vinai/phobert-base-v2) |

## How it works

```mermaid
flowchart LR
    A[Your computer<br/>steps 1 to 4] -->|copy repository| B[Google Drive]
    B --> C[Colab notebook<br/>T4 GPU]
    C -->|predictions| B
    B -->|copy predictions back| D[Your computer<br/>steps 6 to 12]
```

The notebooks read and write the repository folder on Google Drive. Nothing is kept inside the Colab runtime, so a lost connection loses no finished work.

## Step 1: copy the repository to Google Drive

Copy the repository folder to `MyDrive/KLTN/it-skill-gap-vn/` and keep the same folders. Colab needs only these parts:

| Folder or file | Why |
|---|---|
| `src/`, `configs/`, `requirements-gpu.txt` | Code and settings |
| `data/icain/gold/` | Training labels for PhoBERT (step 5b) |
| `data/job_postings_2026/evaluation/` | Development set, test set and test set lock |
| `models/pretrained/Qwen3-8B/` | Qwen3-8B weights (step 5a) |
| `models/pretrained/phobert-base-v2/` | PhoBERT weights (step 5b) |

If your copy is in another folder, change `PROJECT_DIR` in the first cell of each notebook.

## Step 2: open a notebook and select a GPU

1. Open Google Drive, go to `it-skill-gap-vn/notebooks/` and open the notebook with Google Colaboratory:
   - [`step5a_qwen3_colab.ipynb`](../notebooks/step5a_qwen3_colab.ipynb) for Qwen3-8B
   - [`step5b_phobert_colab.ipynb`](../notebooks/step5b_phobert_colab.ipynb) for PhoBERT
2. Select **Runtime > Change runtime type > T4 GPU**, then **Save**.

## Step 3: run the cells from top to bottom

| Cell | What it does | What you should see |
|---|---|---|
| Setup | Connects Google Drive and opens the repository folder | A Google sign-in window, then the folder path |
| Install and check | Installs the libraries and checks data, weights and GPU | `Result: READY` |
| Run | Runs the model | Progress such as `40/100` |
| Output | Lists the prediction files | `qwen.jsonl` or `phobert.jsonl` |

Run the next cell only when the check prints `Result: READY`. If it prints `NOT READY`, it lists what is missing.

**Time on a T4 GPU** (Qwen3-8B needs about 40 to 60 seconds per posting)

| Run | Postings | Time |
|---|---:|---|
| Qwen3-8B, test set | 100 | About 1 to 1.5 hours |
| Qwen3-8B, development set | 1,486 | About 17 to 25 hours, over several sessions |

## Step 4: when the session stops

A free Colab session stops after some hours or when the browser is idle. Finished postings are already saved on Drive. To continue:

1. Reconnect, or select **Runtime > Disconnect and delete runtime** and connect again.
2. Run **Setup** and **Install and check** again. The check shows how many postings are done.
3. Run the same model cell again. It skips postings that already have a prediction.

If Colab gives no GPU for some time, wait until the next day or use [Kaggle](run_on_kaggle.md) for step 5a.

## Step 5: copy the results to your computer

Copy these folders from Drive to the same place in your local repository:

| From Google Drive | Content |
|---|---|
| `data/job_postings_2026/skills/predictions/test/` | Test set predictions of both models |
| `data/job_postings_2026/skills/predictions/dev/` | Development set predictions of Qwen3-8B |
| `data/job_postings_2026/skills/models/*_icain_check.json` | PhoBERT scores on the ICAIN test set |

Then check the files on your computer:

```bash
python src/models/run_models.py check --model qwen
python src/pipeline.py
```

The pipeline status should show step 5a and step 5b as `DONE`. Continue with step 6 in [analysis.md](analysis.md).

## Tips

- Run one notebook at a time for the same split. Two runs that write the same `qwen.jsonl` can overwrite each other.
- Clear the notebook output before you save it (**Edit > Clear all outputs**), so the notebook on Drive stays small and clean.
- When you finish, select **Runtime > Disconnect and delete runtime** to free the GPU.
