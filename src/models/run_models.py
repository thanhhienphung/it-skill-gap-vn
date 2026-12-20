# -*- coding: utf-8 -*-
"""Model runs for skill extraction (pipeline step 5).

Step 5a: Qwen3-8B zero-shot extraction (EXP02). Needs an NVIDIA GPU with about 8 GB of memory or more,
         for example a free T4 on Google Colab (notebooks/step5a_qwen3_colab.ipynb).
Step 5b: PhoBERT token classification (EXP03). A GPU is recommended (notebooks/step5b_phobert_colab.ipynb).
         Without a GPU it runs on the CPU, several times slower.

Usage (from the repository root):
    python src/models/run_models.py check --model qwen              # pre-flight check, no model is run
    python src/models/run_models.py qwen --split test               # locked test set
    python src/models/run_models.py qwen --split dev                # development set
    python src/models/run_models.py phobert                         # retrain 5 seeds, save models, predict the test set
                                                                    # with postings truncated at 256 tokens (as in ICAIN)
    python src/models/run_models.py phobert-sliding                 # predict whole postings with a sliding window
                                                                    # (the main EXP03 predictions)

Inputs:
    configs/normalization_map.json, data/icain/gold/{train,val,test}_gold.jsonl,
    data/job_postings_2026/evaluation/*.jsonl
Outputs (inside KLTN_DATA, default data/job_postings_2026):
    skills/predictions/<split>/qwen.jsonl, qwen_raw.jsonl, qwen_meta.json
    skills/predictions/test/phobert_truncated256_s<seed>.jsonl and phobert_truncated256.jsonl (seed 42), from `phobert`
    skills/predictions/test/phobert_sliding_s<seed>.jsonl and phobert.jsonl (seed 42), from `phobert-sliding`
    (phobert.jsonl is the EXP03 input of src/analysis/extract_skills.py)
    skills/models/phobert_s<seed>/ and skills/models/phobert*_icain_check.json

Environment variables:
    KLTN_DATA          data directory (default data/job_postings_2026)
    KLTN_QWEN_DIR      Qwen3-8B weights (default models/pretrained/Qwen3-8B)
    KLTN_PHOBERT_DIR   PhoBERT-base-v2 weights (default models/pretrained/phobert-base-v2)
    When a folder is missing the model is loaded from Hugging Face (Qwen3-8B at QWEN_REVISION). PhoBERT-base-v2 is
    gated on Hugging Face and then needs an access token. models/pretrained/versions.json records the revisions.

Every run is resumable: postings that already have a prediction are skipped, and trained seeds are reloaded.

Reproducibility: Qwen3-8B is pinned to the ICAIN revision, loaded in 4-bit NF4 and decoded greedily (temperature 0,
thinking disabled, at most 1,024 new tokens). The ICAIN PhoBERT runs did not save their models, so PhoBERT is retrained
with the original data and hyper-parameters (8 epochs, learning rate 3e-5, batch 16, max length 256, 5 seeds) and
saved; the micro-F1 on the 286 ICAIN test postings is printed for comparison with the paper (mean 0.610).
"""
import argparse
import datetime
import inspect
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # src/

import icain_utils  # noqa: E402
from common import DATA_DIR, ICAIN_DIR, REPO_ROOT, data_path, load_alias_map, load_split, read_jsonl, write_jsonl  # noqa: E402

QWEN_REVISION = "b968826d9c46dd6066d109eabc6255188de91218"  # revision used in the ICAIN paper; do not change
QWEN_MAX_NEW_TOKENS = 1024
PHOBERT_SEEDS = [42, 13, 123, 7, 2024]  # the first seed is the primary model, as in the ICAIN paper
PHOBERT_TRAINING = dict(learning_rate=3e-5, per_device_train_batch_size=16, per_device_eval_batch_size=16,
                        num_train_epochs=8, weight_decay=0.01)
SLIDING_WINDOW_OVERLAP = 32  # words shared by consecutive windows

PRETRAINED_DIR = os.path.join(REPO_ROOT, "models", "pretrained")
QWEN_DIR = os.environ.get("KLTN_QWEN_DIR") or os.path.join(PRETRAINED_DIR, "Qwen3-8B")
PHOBERT_DIR = os.environ.get("KLTN_PHOBERT_DIR") or os.path.join(PRETRAINED_DIR, "phobert-base-v2")

PAPER_REFERENCE = ("ICAIN paper (5 seeds): mean micro-F1 0.610 (SD 0.037), macro-F1 0.455. "
                   "The retrained models match when the mean above is close to these values.")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def resolve_model_source(local_dir, hub_id, revision=None):
    """Return (path or hub id, extra kwargs for from_pretrained), preferring a pre-downloaded local copy."""
    if local_dir and os.path.exists(os.path.join(local_dir, "config.json")):
        print("Loading model from", local_dir)
        return local_dir, {}
    print("Downloading model from Hugging Face:", hub_id, revision or "")
    return hub_id, ({"revision": revision} if revision else {})


def prediction_path(split, filename):
    return data_path("skills", "predictions", split, filename)


def phobert_model_dir(seed):
    return os.path.dirname(data_path("skills", "models", f"phobert_s{seed}", "config.json"))


def load_icain_test():
    return read_jsonl(os.path.join(ICAIN_DIR, "gold", "test_gold.jsonl"))


def evaluate_on_icain(gold_docs, predictions):
    result = icain_utils.evaluate(icain_utils.docs_to_id_map(gold_docs), icain_utils.docs_to_id_map(predictions))
    return result["micro_f1"], result["macro_f1"]


def write_json(obj, path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, ensure_ascii=False)


# --------------------------------------------------------------------------- #
# Qwen3-8B (EXP02)
# --------------------------------------------------------------------------- #
def run_qwen(args):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    docs = load_split(args.split)

    out_path = prediction_path(args.split, "qwen.jsonl")
    raw_path = prediction_path(args.split, "qwen_raw.jsonl")
    predictions = read_jsonl(out_path) if os.path.exists(out_path) else []
    raw_outputs = read_jsonl(raw_path) if os.path.exists(raw_path) else []
    done = {p["id"] for p in predictions}

    model_id, extra = resolve_model_source(QWEN_DIR, icain_utils.CFG["LLM_MODEL"], QWEN_REVISION)
    tokenizer = AutoTokenizer.from_pretrained(model_id, **extra)
    model = AutoModelForCausalLM.from_pretrained(
        model_id, **extra, torch_dtype="auto", device_map="auto",
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.float16,
                                               bnb_4bit_quant_type="nf4"))

    @torch.no_grad()
    def generate(text):
        messages = [{"role": "system", "content": icain_utils.LLM_SYSTEM_PROMPT},
                    {"role": "user", "content": icain_utils.llm_user_prompt(text)}]
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                               enable_thinking=False)
        inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
        output = model.generate(**inputs, max_new_tokens=QWEN_MAX_NEW_TOKENS, do_sample=False, temperature=None,
                                top_p=None, top_k=None, pad_token_id=tokenizer.eos_token_id)
        return tokenizer.decode(output[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)

    for i, doc in enumerate(docs):
        if doc["id"] in done:
            continue
        raw = generate(doc["text"])
        entities = icain_utils.repair_offsets(doc["text"], icain_utils.parse_llm_json(raw))
        for e in entities:
            e["hallucinated"] = e["start"] == -1  # span not found verbatim in the posting
        predictions.append({"id": doc["id"], "entities": entities})
        raw_outputs.append({"id": doc["id"], "raw": raw})
        if (i + 1) % 10 == 0 or i == len(docs) - 1:
            write_jsonl(predictions, out_path)
            write_jsonl(raw_outputs, raw_path)
            print(f"{len(predictions)}/{len(docs)}", flush=True)

    write_jsonl(predictions, out_path)
    write_jsonl(raw_outputs, raw_path)
    write_json({"model": model_id, "revision": QWEN_REVISION, "temperature": 0.0, "load_in_4bit": True,
                "enable_thinking": False, "max_new_tokens": QWEN_MAX_NEW_TOKENS, "split": args.split,
                "n_postings": len(docs), "date": datetime.datetime.now().isoformat()},
               prediction_path(args.split, "qwen_meta.json"))


# --------------------------------------------------------------------------- #
# PhoBERT (EXP03)
# --------------------------------------------------------------------------- #
def run_phobert(args):
    import numpy as np
    from datasets import Dataset
    from transformers import (AutoModelForTokenClassification, AutoTokenizer, DataCollatorForTokenClassification,
                              Trainer, TrainingArguments, set_seed)

    train_docs = read_jsonl(os.path.join(ICAIN_DIR, "gold", "train_gold.jsonl"))
    val_docs = read_jsonl(os.path.join(ICAIN_DIR, "gold", "val_gold.jsonl"))
    icain_test = load_icain_test()
    test_2026 = load_split("test")
    alias_map = load_alias_map()
    model_name, extra = resolve_model_source(PHOBERT_DIR, icain_utils.CFG["PHOBERT_MODEL"])
    tokenizer = AutoTokenizer.from_pretrained(model_name, **extra)
    columns = ["input_ids", "attention_mask", "labels"]

    def encode(docs):
        features = {k: [] for k in columns + ["word_spans", "first_pos", "id", "text"]}
        for d in docs:
            example = icain_utils.encode_example(d["text"], d.get("entities", []), tokenizer,
                                                 icain_utils.CFG["MAX_LEN"])
            for k in columns + ["word_spans", "first_pos"]:
                features[k].append(example[k])
            features["id"].append(d["id"])
            features["text"].append(d["text"])
        return features

    train_features, val_features = encode(train_docs), encode(val_docs)
    trainer_kwargs_key = "processing_class" if "processing_class" in inspect.signature(Trainer.__init__).parameters \
        else "tokenizer"
    scores = []
    for seed in PHOBERT_SEEDS:
        model_dir = phobert_model_dir(seed)
        already_trained = os.path.exists(os.path.join(model_dir, "config.json"))
        set_seed(seed)
        if already_trained:
            model = AutoModelForTokenClassification.from_pretrained(model_dir)
        else:
            model = AutoModelForTokenClassification.from_pretrained(
                model_name, **extra, num_labels=len(icain_utils.LABEL_LIST), id2label=icain_utils.ID2LABEL,
                label2id=icain_utils.LABEL2ID)
        training_args = TrainingArguments(output_dir=model_dir, eval_strategy="epoch", save_strategy="no",
                                          logging_steps=50, seed=seed, report_to="none", **PHOBERT_TRAINING)
        trainer = Trainer(model=model, args=training_args,
                          train_dataset=Dataset.from_dict({k: train_features[k] for k in columns}),
                          eval_dataset=Dataset.from_dict({k: val_features[k] for k in columns}),
                          data_collator=DataCollatorForTokenClassification(tokenizer),
                          **{trainer_kwargs_key: tokenizer})
        if not already_trained:
            trainer.train()
            trainer.save_model(model_dir)  # the ICAIN runs did not save their models
            tokenizer.save_pretrained(model_dir)

        def predict(docs):
            features = encode(docs)
            logits = trainer.predict(Dataset.from_dict({k: features[k] for k in columns})).predictions
            label_ids = np.argmax(logits, axis=2)
            results = []
            for i in range(len(features["id"])):
                entities = icain_utils.decode_example(features["word_spans"][i], features["first_pos"][i],
                                                      label_ids[i], features["text"][i])
                for e in entities:
                    e["canonical"] = alias_map.get(e["text"].lower(), e["text"])
                results.append({"id": features["id"][i], "entities": entities})
            return results

        micro, macro = evaluate_on_icain(icain_test, predict(icain_test))
        scores.append({"seed": seed, "icain_micro_f1": micro, "icain_macro_f1": macro})
        print(f"seed {seed}: ICAIN test (286 postings) micro-F1={micro:.4f} macro-F1={macro:.4f}", flush=True)
        test_predictions = predict(test_2026)
        write_jsonl(test_predictions, prediction_path("test", f"phobert_truncated256_s{seed}.jsonl"))
        if seed == PHOBERT_SEEDS[0]:
            write_jsonl(test_predictions, prediction_path("test", "phobert_truncated256.jsonl"))

    write_json(scores, data_path("skills", "models", "phobert_icain_check.json"))
    print(PAPER_REFERENCE)


def run_phobert_sliding(args):
    """Label whole postings with overlapping windows, reusing the saved PhoBERT models (no retraining).

    This command writes the main EXP03 predictions: phobert.jsonl (seed 42) and phobert_sliding_s<seed>.jsonl.

    The `phobert` command truncates each posting at 256 tokens, as in the ICAIN paper. Postings from 2026 are about
    twice as long, and many skills appear near the end, so this command splits each posting at word boundaries into
    windows of at most 256 tokens that overlap by SLIDING_WINDOW_OVERLAP words, then merges the word labels.
    """
    import torch
    from transformers import AutoModelForTokenClassification, AutoTokenizer

    device = "cuda" if torch.cuda.is_available() else "cpu"
    icain_test = load_icain_test()
    test_2026 = load_split("test")
    alias_map = load_alias_map()
    max_len = icain_utils.CFG["MAX_LEN"]

    def label_posting(model, tokenizer, text):
        words = icain_utils.split_words(text)
        subword_ids = []
        for word, _, _ in words:
            ids = tokenizer.convert_tokens_to_ids(tokenizer.tokenize(word)) or [tokenizer.unk_token_id or 0]
            subword_ids.append(ids[: max_len - 2])
        tags = [None] * len(words)
        window_start = 0
        while window_start < len(words):
            input_ids, first_positions, j = [tokenizer.cls_token_id], [], window_start
            while j < len(words) and len(input_ids) + len(subword_ids[j]) + 1 <= max_len:
                first_positions.append(len(input_ids))
                input_ids.extend(subword_ids[j])
                j += 1
            input_ids.append(tokenizer.sep_token_id)
            with torch.no_grad():
                logits = model(input_ids=torch.tensor([input_ids], device=device)).logits[0]
            predicted = logits.argmax(-1).tolist()
            is_last_window = j >= len(words)
            for k, position in enumerate(first_positions):
                w = window_start + k
                # keep the first label of each word; skip the overlapping tail unless this is the last window
                if tags[w] is None and (is_last_window or k < len(first_positions) - SLIDING_WINDOW_OVERLAP):
                    tags[w] = icain_utils.ID2LABEL[int(predicted[position])]
            if is_last_window:
                break
            window_start = max(j - SLIDING_WINDOW_OVERLAP, window_start + 1)

        entities, current = [], None
        for (_, start, end), tag in zip(words, tags):
            tag = tag or "O"
            if tag.startswith("B-"):
                if current:
                    entities.append(current)
                current = {"start": start, "end": end, "category": tag[2:]}
            elif tag.startswith("I-") and current is not None:
                current["end"] = end
            elif current:
                entities.append(current)
                current = None
        if current:
            entities.append(current)
        for e in entities:
            e["text"] = text[e["start"]:e["end"]]
            e["canonical"] = alias_map.get(e["text"].lower(), e["text"])
        return entities

    scores = []
    for seed in PHOBERT_SEEDS:
        model_dir = phobert_model_dir(seed)
        if not os.path.exists(os.path.join(model_dir, "config.json")):
            print("Missing model", model_dir, "- run the `phobert` command first.")
            continue
        tokenizer = AutoTokenizer.from_pretrained(model_dir)
        model = AutoModelForTokenClassification.from_pretrained(model_dir).to(device).eval()
        icain_predictions = [{"id": d["id"], "entities": label_posting(model, tokenizer, d["text"])}
                             for d in icain_test]
        micro, macro = evaluate_on_icain(icain_test, icain_predictions)
        scores.append({"seed": seed, "icain_micro_f1": micro, "icain_macro_f1": macro})
        print(f"seed {seed} (sliding window): ICAIN test micro-F1={micro:.4f} macro-F1={macro:.4f}", flush=True)
        test_predictions = [{"id": d["id"], "entities": label_posting(model, tokenizer, d["text"])}
                            for d in test_2026]
        write_jsonl(test_predictions, prediction_path("test", f"phobert_sliding_s{seed}.jsonl"))
        if seed == PHOBERT_SEEDS[0]:
            write_jsonl(test_predictions, prediction_path("test", "phobert.jsonl"))  # main EXP03 input

    write_json(scores, data_path("skills", "models", "phobert_sliding_icain_check.json"))
    print("Sliding-window prediction finished.")


# --------------------------------------------------------------------------- #
# Pre-flight check (CPU or GPU; loads no model weights)
# --------------------------------------------------------------------------- #
def run_check(args):
    """Check inputs, weights, tokenizers, libraries and GPU for step 5a (qwen), 5b (phobert) or both."""
    problems, warnings = [], []
    want_qwen, want_phobert = args.model in ("qwen", "all"), args.model in ("phobert", "all")

    def report(ok, label, detail="", required=True):
        print(f"  [{'OK' if ok else ('MISSING' if required else 'WARN')}] {label}{(': ' + detail) if detail else ''}")
        if not ok:
            (problems if required else warnings).append(label)

    print("Data directory:", DATA_DIR)
    print("\nInputs")
    for split in (("dev", "test") if want_qwen else ("test",)):
        try:
            report(True, f"split {split}", f"{len(load_split(split))} postings")
        except OSError as exc:
            report(False, f"split {split}", str(exc))
    if want_phobert:
        for name in ("train_gold.jsonl", "val_gold.jsonl", "test_gold.jsonl"):
            path = os.path.join(ICAIN_DIR, "gold", name)
            report(os.path.exists(path), f"ICAIN {name}",
                   f"{len(read_jsonl(path))} postings" if os.path.exists(path) else path)
    report(bool(load_alias_map()), "configs/normalization_map.json")

    print("\nModel weights")
    models = ([("Qwen3-8B", QWEN_DIR)] if want_qwen else []) + ([("PhoBERT-base-v2", PHOBERT_DIR)] if want_phobert else [])
    for label, local_dir in models:
        found = os.path.exists(os.path.join(local_dir, "config.json"))
        report(found, label, local_dir)
        if not found:
            continue
        try:
            from transformers import AutoTokenizer
            report(True, f"{label} tokenizer", f"{len(AutoTokenizer.from_pretrained(local_dir))} tokens")
        except Exception as exc:  # noqa: BLE001 - report any loading problem
            report(False, f"{label} tokenizer", f"{type(exc).__name__}: {str(exc).splitlines()[0][:120]}")
    versions = os.path.join(os.path.dirname(QWEN_DIR), "versions.json")
    if want_qwen and os.path.exists(versions):
        recorded = open(versions, encoding="utf-8").read()
        report(QWEN_REVISION in recorded, "Qwen3-8B revision",
               QWEN_REVISION[:12] + (" recorded in versions.json" if QWEN_REVISION in recorded else " not found"))

    print("\nRuntime")
    try:
        import torch
        gpu = torch.cuda.is_available()
        detail = (f"{torch.cuda.get_device_name(0)}, "
                  f"{torch.cuda.get_device_properties(0).total_memory / 2**30:.1f} GB") if gpu else "no CUDA device"
        report(gpu, "GPU", detail if gpu or want_qwen else detail + " (PhoBERT runs on the CPU, more slowly)",
               required=want_qwen)
    except ImportError:
        report(False, "PyTorch", "not installed")
    modules = ["transformers", "accelerate"] + (["bitsandbytes"] if want_qwen else []) + (["datasets"] if want_phobert else [])
    for module in modules:
        try:
            __import__(module)
            report(True, module)
        except Exception as exc:  # noqa: BLE001 - bitsandbytes raises RuntimeError without CUDA
            report(False, module, type(exc).__name__)

    print("\nProgress")
    if want_qwen:
        for split in ("test", "dev"):
            path = prediction_path(split, "qwen.jsonl")
            done = len(read_jsonl(path)) if os.path.exists(path) else 0
            print(f"  qwen --split {split:<4} {done}/{len(load_split(split))} postings predicted")
    if want_phobert:
        trained = [s for s in PHOBERT_SEEDS if os.path.exists(os.path.join(phobert_model_dir(s), "config.json"))]
        print(f"  phobert                 {len(trained)}/{len(PHOBERT_SEEDS)} seeds trained {trained}")
        truncated = [s for s in PHOBERT_SEEDS
                     if os.path.exists(prediction_path("test", f"phobert_truncated256_s{s}.jsonl"))]
        print(f"  phobert                 {len(truncated)}/{len(PHOBERT_SEEDS)} seeds with truncated predictions")
        sliding = [s for s in PHOBERT_SEEDS if os.path.exists(prediction_path("test", f"phobert_sliding_s{s}.jsonl"))]
        print(f"  phobert-sliding         {len(sliding)}/{len(PHOBERT_SEEDS)} seeds with sliding-window predictions"
              + (" (phobert.jsonl ready)" if os.path.exists(prediction_path("test", "phobert.jsonl")) else ""))

    step = {"qwen": "step 5a", "phobert": "step 5b", "all": "steps 5a and 5b"}[args.model]
    print(f"\nResult: {'READY' if not problems else 'NOT READY'} for {step}"
          + (f" (missing: {', '.join(problems)})" if problems else "")
          + (f". Warnings: {', '.join(warnings)}" if warnings else ""))
    sys.exit(1 if problems else 0)


# --------------------------------------------------------------------------- #
# Command-line interface
# --------------------------------------------------------------------------- #
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    qwen = commands.add_parser("qwen", help="zero-shot skill extraction with Qwen3-8B (EXP02)")
    qwen.add_argument("--split", choices=["dev", "test", "all"], required=True)
    commands.add_parser("phobert", help="retrain PhoBERT with 5 seeds and predict the test set truncated at 256 tokens")
    commands.add_parser("phobert-sliding",
                        help="predict whole postings with a sliding window using the saved models (main EXP03 input)")
    check = commands.add_parser("check", help="verify inputs, model weights, tokenizers and GPU without running models")
    check.add_argument("--model", choices=["qwen", "phobert", "all"], default="all",
                       help="qwen: step 5a (GPU required), phobert: step 5b (GPU optional), all: both")
    return parser


def main():
    args = build_parser().parse_args()
    {"qwen": run_qwen, "phobert": run_phobert, "phobert-sliding": run_phobert_sliding,
     "check": run_check}[args.command](args)


if __name__ == "__main__":
    main()
