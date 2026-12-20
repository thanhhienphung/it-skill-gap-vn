# Skill extraction models (steps 5a and 5b)

**English** | [Tiếng Việt](models.vi.md)

Step 5 runs two models on the same postings. Each model is a separate step with its own notebook, so they can run on different days or different machines. Steps 1 to 4 are in [`data_collection.md`](data_collection.md), and steps 6 to 12 in [`analysis.md`](analysis.md).

| | Step 5a: Qwen3-8B | Step 5b: PhoBERT |
|---|---|---|
| Configuration | EXP02 | EXP03 |
| Method | Large language model, zero-shot. It reads a posting and returns a list of skills, without training | Vietnamese language model. It is fine-tuned on the ICAIN labels, then tags skills word by word |
| Input | Development set, test set | ICAIN labels (training), test set |
| Hardware | NVIDIA GPU with about 8 GB or more (Colab T4) | GPU recommended. It also runs on a CPU, more slowly |
| Notebook | [`step5a_qwen3_colab.ipynb`](../notebooks/step5a_qwen3_colab.ipynb) | [`step5b_phobert_colab.ipynb`](../notebooks/step5b_phobert_colab.ipynb) |
| Weights | `models/pretrained/Qwen3-8B` | `models/pretrained/phobert-base-v2` |
| Script | `src/models/run_models.py` | `src/models/run_models.py` |

Both steps need step 4 (locked test set). Neither step needs the other.

## Before you start

1. **Same folders everywhere.** The commands use paths relative to the repository root. On Google Colab, the repository is copied to `MyDrive/KLTN/it-skill-gap-vn/` with the same folders.
2. **Model weights** go in `models/pretrained/`. Other locations can be set with `KLTN_QWEN_DIR` and `KLTN_PHOBERT_DIR`.
3. **Libraries:** install [PyTorch](https://pytorch.org/get-started/locally/), then `pip install -r requirements-gpu.txt`. Colab already has PyTorch.
4. **Check before running.** The `check` command reads the inputs, the weights, the tokenizer and the hardware without running a model. It ends with `Result: READY` or `Result: NOT READY` and lists what is missing.

## Step 5a: Qwen3-8B

```bash
python src/models/run_models.py check --model qwen
python src/models/run_models.py qwen --split test         # locked test set (100 postings)
python src/models/run_models.py qwen --split dev          # development set (1,486 postings)
```

The test set predictions are scored in step 8. The development set predictions give the list of new skill names reviewed in step 7.

| Setting | Value |
|---|---|
| Model revision | `b968826d9c46dd6066d109eabc6255188de91218` |
| Precision | 4-bit NF4 (bitsandbytes) |
| Decoding | `temperature = 0`, thinking mode off, at most 1,024 output tokens |
| Prompt | Same as the ICAIN paper, so results are comparable |

Outputs in `data/job_postings_2026/skills/predictions/<split>/`:

| File | Content |
|---|---|
| `qwen.jsonl` | Skills found in each posting, with their position in the text |
| `qwen_raw.jsonl` | Raw model answer for each posting |
| `qwen_meta.json` | Model, revision, settings, date and number of postings |

## Step 5b: PhoBERT

```bash
python src/models/run_models.py check --model phobert
python src/models/run_models.py phobert            # fine-tune 5 seeds, predict the first 256 tokens of each posting
python src/models/run_models.py phobert-sliding    # predict whole postings with a sliding window (main result)
```

| Setting | Value |
|---|---|
| Base model | `vinai/phobert-base-v2` |
| Training data | ICAIN gold labels (`data/icain/gold/train_gold.jsonl`, `val_gold.jsonl`) |
| Training | 8 epochs, learning rate 3e-5, batch size 16, maximum length 256 tokens |
| Seeds | 42, 13, 123, 7, 2024 |
| Sliding window | Windows of at most 256 tokens cut at word boundaries, 32 words of overlap |

PhoBERT reads at most 256 tokens at a time. Postings from 2026 are much longer than the ICAIN postings, so reading only the first 256 tokens misses most skills. The `phobert-sliding` command reuses the 5 trained models and reads each posting window by window. Its seed 42 result is the main EXP03 result. The 256-token result is kept for comparison with the paper.

Outputs:

| File | Content |
|---|---|
| `skills/models/phobert_s<seed>/` | Trained model of each seed |
| `skills/predictions/test/phobert.jsonl` | Main EXP03 result: sliding window, seed 42 |
| `skills/predictions/test/phobert_sliding_s<seed>.jsonl` | Sliding window, each seed |
| `skills/predictions/test/phobert_truncated256.jsonl`, `phobert_truncated256_s<seed>.jsonl` | First 256 tokens only, as in the ICAIN paper |
| `skills/models/phobert_icain_check.json`, `phobert_sliding_icain_check.json` | Scores of each seed on the 286 ICAIN test postings |

The ICAIN check confirms that training matches the paper: the mean micro-F1 of the 5 seeds on the ICAIN test set should be close to 0.610.

## Running on Google Colab

1. Copy the repository to Google Drive with the same folders, and the weights to `models/pretrained/`.
2. Open the notebook of the step in Colab.
3. Select **Runtime > Change runtime type > T4 GPU**.
4. Run the cells from top to bottom. The first cells mount Google Drive, install the libraries and run `check`.
5. Copy `data/job_postings_2026/skills/predictions/` back to your local repository. For step 5b, also copy the two `*_icain_check.json` files from `skills/models/`. The trained models stay on Drive.

## Resuming

Every command can be stopped and run again. Postings that already have a prediction and seeds that are already trained are skipped. On Colab, if the session ends, reconnect and run the notebook again from the top.

## Next steps

After step 5, run `python src/pipeline.py` to see the next step. Gold labels, scoring and comparison of all configurations are described in [`analysis.md`](analysis.md).
