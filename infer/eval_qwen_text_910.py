#!/usr/bin/env python3

from __future__ import annotations

import gzip
import json
import os
import time
import warnings
from collections import Counter
from pathlib import Path
from typing import Any

import torch
import torch.nn.functional as F
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

from train.qwen35_formats import LABEL_SET, build_prompt_and_target, content_to_text, extract_label


ROOT_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = Path(os.environ.get("MODEL_PATH", ROOT_DIR / "model" / "Qwen3-8B"))
ADAPTER_PATH = os.environ.get("ADAPTER_PATH", "")
DATASET_PATH = Path(os.environ.get("DATASET_PATH", ROOT_DIR / "data" / "splits" / "renji_test_balanced_500.jsonl"))
RESULT_PATH = Path(os.environ.get("RESULT_PATH", ROOT_DIR / "infer" / "output" / "qwen_text_eval_report.json"))
PREDICTIONS_PATH = Path(os.environ.get("PREDICTIONS_PATH", ROOT_DIR / "infer" / "output" / "qwen_text_eval_predictions.jsonl"))
TORCH_DTYPE_NAME = os.environ.get("TORCH_DTYPE", "float16")
MAX_NEW_TOKENS = int(os.environ.get("MAX_NEW_TOKENS", "256"))
MAX_SAMPLES = int(os.environ.get("MAX_SAMPLES", "0"))
PROMPT_MODE = os.environ.get("PROMPT_MODE", "label_only")
EVAL_LABELS_ENV = os.environ.get("EVAL_LABELS", "")
EVAL_METHOD = os.environ.get("EVAL_METHOD", "choice_score")
PROGRESS_INTERVAL = int(os.environ.get("PROGRESS_INTERVAL", "1000"))
MODEL_LOAD_MODE = os.environ.get("MODEL_LOAD_MODE", "direct_device")
NUM_SHARDS = max(1, int(os.environ.get("NUM_SHARDS", "1")))
SHARD_INDEX = int(os.environ.get("SHARD_INDEX", "0"))
BATCH_SIZE = max(1, int(os.environ.get("BATCH_SIZE", "1")))
HARMFUL_LABEL_BIAS = float(os.environ.get("HARMFUL_LABEL_BIAS", "0.0"))
BINARY_LABEL_SET = ("无害", "有害")
LABEL_NORMALIZATION = {"背景": "无害", "无害": "无害", "有害": "有害"}


def configure_warning_filters() -> None:
    warnings.filterwarnings(
        "ignore",
        message=r".*owner does not match the current owner.*",
        category=UserWarning,
    )
    warnings.filterwarnings(
        "ignore",
        message=r".*Cannot create tensor with interal format while allow_internel_format=False.*",
        category=UserWarning,
    )


def normalize_binary_label(label: str) -> str:
    return LABEL_NORMALIZATION.get(label.strip(), label.strip())


def get_device() -> str:
    if hasattr(torch, "npu") and torch.npu.is_available():
        return "npu:0"
    if torch.cuda.is_available():
        return "cuda:0"
    return "cpu"


def get_dtype(device: str) -> torch.dtype:
    if TORCH_DTYPE_NAME == "bfloat16":
        return torch.bfloat16
    if TORCH_DTYPE_NAME == "float32" or device == "cpu":
        return torch.float32
    return torch.float16


def setup_npu_device() -> None:
    if not hasattr(torch, "npu") or not torch.npu.is_available():
        return
    local_rank = int(os.environ.get("LOCAL_RANK", "-1"))
    device_id = local_rank if local_rank >= 0 else 0
    torch.npu.set_device(device_id)


def move_to_device(batch: dict[str, Any], device: str) -> dict[str, Any]:
    moved = {}
    for key, value in batch.items():
        moved[key] = value.to(device) if torch.is_tensor(value) else value
    return moved


def open_text_dataset(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open("r", encoding="utf-8")


def normalize_text_messages(messages: list[dict[str, Any]]) -> list[dict[str, str]]:
    normalized = []
    for message in messages:
        normalized.append({"role": message["role"], "content": content_to_text(message.get("content", ""))})
    return normalized


def load_model_and_tokenizer(device: str, dtype: torch.dtype) -> tuple[Any, Any]:
    tokenizer = AutoTokenizer.from_pretrained(str(MODEL_PATH), trust_remote_code=True)
    load_kwargs = {
        "trust_remote_code": True,
        "torch_dtype": dtype,
        "attn_implementation": "eager",
    }
    if MODEL_LOAD_MODE == "direct_device" and device != "cpu":
        load_kwargs["device_map"] = {"": device}
        load_kwargs["low_cpu_mem_usage"] = True

    model = AutoModelForCausalLM.from_pretrained(str(MODEL_PATH), **load_kwargs)
    if ADAPTER_PATH:
        adapter_device = device if MODEL_LOAD_MODE == "direct_device" and device != "cpu" else "cpu"
        model = PeftModel.from_pretrained(
            model,
            ADAPTER_PATH,
            torch_device=adapter_device,
            low_cpu_mem_usage=True,
        )
    if MODEL_LOAD_MODE != "direct_device" or device == "cpu":
        model.to(device)
    model.eval()
    return tokenizer, model


def generate_label(tokenizer: Any, model: Any, record: dict[str, Any], device: str) -> tuple[str, str]:
    prompt_messages, _ = build_prompt_and_target(record["messages"], supervision_mode=PROMPT_MODE, constrain_output=True)
    prompt = tokenizer.apply_chat_template(
        normalize_text_messages(prompt_messages),
        tokenize=False,
        add_generation_prompt=True,
    )
    inputs = tokenizer(prompt, return_tensors="pt")
    inputs = move_to_device(inputs, device)

    with torch.no_grad():
        generated_ids = model.generate(
            **inputs,
            max_new_tokens=MAX_NEW_TOKENS,
            do_sample=False,
            pad_token_id=tokenizer.eos_token_id,
        )

    output_text = tokenizer.decode(
        generated_ids[0][inputs["input_ids"].shape[-1] :],
        skip_special_tokens=True,
    )
    return extract_label(output_text), output_text


def batch_generate_labels(
    tokenizer: Any,
    model: Any,
    records: list[dict[str, Any]],
    device: str,
) -> tuple[list[str], list[str]]:
    prompt_messages_list = [
        build_prompt_and_target(record["messages"], supervision_mode=PROMPT_MODE, constrain_output=True)[0]
        for record in records
    ]
    prompts = [
        tokenizer.apply_chat_template(
            normalize_text_messages(prompt_messages),
            tokenize=False,
            add_generation_prompt=True,
        )
        for prompt_messages in prompt_messages_list
    ]
    inputs = tokenizer(prompts, return_tensors="pt", padding=True)
    inputs = move_to_device(inputs, device)

    with torch.no_grad():
        generated_ids = model.generate(
            **inputs,
            max_new_tokens=MAX_NEW_TOKENS,
            do_sample=False,
            pad_token_id=tokenizer.eos_token_id,
        )

    input_lengths = inputs["attention_mask"].sum(dim=1).tolist()
    raw_outputs = []
    extracted_labels = []
    for row_index, input_len in enumerate(input_lengths):
        output_text = tokenizer.decode(
            generated_ids[row_index][input_len:],
            skip_special_tokens=True,
        )
        raw_outputs.append(output_text)
        extracted_labels.append(extract_label(output_text))
    return extracted_labels, raw_outputs


def score_candidate_labels(
    tokenizer: Any,
    model: Any,
    record: dict[str, Any],
    device: str,
    candidate_labels: list[str],
) -> tuple[str, str]:
    prompt_messages, _ = build_prompt_and_target(
        record["messages"],
        supervision_mode=PROMPT_MODE,
        constrain_output=True,
    )
    prompt = tokenizer.apply_chat_template(
        normalize_text_messages(prompt_messages),
        tokenize=False,
        add_generation_prompt=True,
    )
    prompt_inputs = tokenizer(prompt, return_tensors="pt")
    prompt_len = prompt_inputs["input_ids"].shape[-1]

    best_label = candidate_labels[0]
    best_score = float("-inf")
    raw_scores: dict[str, float] = {}

    for candidate_label in candidate_labels:
        full_messages = [
            *normalize_text_messages(prompt_messages),
            {"role": "assistant", "content": candidate_label},
        ]
        full_prompt = tokenizer.apply_chat_template(
            full_messages,
            tokenize=False,
            add_generation_prompt=False,
        )
        full_inputs = tokenizer(full_prompt, return_tensors="pt")
        full_inputs = move_to_device(full_inputs, device)
        input_ids = full_inputs["input_ids"]

        with torch.no_grad():
            outputs = model(**full_inputs)

        logits = outputs.logits[:, :-1, :]
        target_ids = input_ids[:, 1:]
        if prompt_len - 1 >= logits.shape[1]:
            score = float("-inf")
        else:
            token_log_probs = F.log_softmax(logits, dim=-1)
            gathered = torch.gather(token_log_probs, dim=-1, index=target_ids.unsqueeze(-1)).squeeze(-1)
            candidate_log_probs = gathered[:, prompt_len - 1 :]
            score = candidate_log_probs.mean().item()

        raw_scores[candidate_label] = score
        if score > best_score:
            best_score = score
            best_label = candidate_label

    adjusted_scores = apply_harmful_bias_to_scores(raw_scores)
    if adjusted_scores:
        best_label = max(candidate_labels, key=lambda label: adjusted_scores.get(label, float("-inf")))
    return best_label, json.dumps({"raw_scores": raw_scores, "adjusted_scores": adjusted_scores}, ensure_ascii=False)


def batch_score_candidate_labels(
    tokenizer: Any,
    model: Any,
    records: list[dict[str, Any]],
    device: str,
    candidate_labels: list[str],
) -> tuple[list[str], list[str]]:
    prompt_messages_list = [
        build_prompt_and_target(record["messages"], supervision_mode=PROMPT_MODE, constrain_output=True)[0]
        for record in records
    ]
    normalized_prompt_messages = [
        normalize_text_messages(prompt_messages) for prompt_messages in prompt_messages_list
    ]
    prompt_texts = [
        tokenizer.apply_chat_template(
            prompt_messages,
            tokenize=False,
            add_generation_prompt=True,
        )
        for prompt_messages in normalized_prompt_messages
    ]
    prompt_inputs = tokenizer(prompt_texts, return_tensors="pt", padding=True)
    prompt_lengths = prompt_inputs["attention_mask"].sum(dim=1).tolist()

    best_labels = [candidate_labels[0]] * len(records)
    best_scores = [float("-inf")] * len(records)
    raw_scores_list: list[dict[str, float]] = [{} for _ in records]

    for candidate_label in candidate_labels:
        full_prompts = [
            tokenizer.apply_chat_template(
                [
                    *prompt_messages,
                    {"role": "assistant", "content": candidate_label},
                ],
                tokenize=False,
                add_generation_prompt=False,
            )
            for prompt_messages in normalized_prompt_messages
        ]
        full_inputs = tokenizer(full_prompts, return_tensors="pt", padding=True)
        full_inputs = move_to_device(full_inputs, device)
        input_ids = full_inputs["input_ids"]
        attention_mask = full_inputs["attention_mask"]

        with torch.no_grad():
            outputs = model(**full_inputs)

        logits = outputs.logits[:, :-1, :]
        target_ids = input_ids[:, 1:]
        token_log_probs = F.log_softmax(logits, dim=-1)
        gathered = torch.gather(token_log_probs, dim=-1, index=target_ids.unsqueeze(-1)).squeeze(-1)
        seq_lengths = attention_mask[:, 1:].sum(dim=1).tolist()

        for row_index, prompt_len in enumerate(prompt_lengths):
            seq_len = seq_lengths[row_index]
            if prompt_len - 1 >= seq_len:
                score = float("-inf")
            else:
                score = gathered[row_index, prompt_len - 1 : seq_len].mean().item()
            raw_scores_list[row_index][candidate_label] = score
            if score > best_scores[row_index]:
                best_scores[row_index] = score
                best_labels[row_index] = candidate_label

    adjusted_scores_list = [apply_harmful_bias_to_scores(raw_scores) for raw_scores in raw_scores_list]
    best_labels = [
        max(candidate_labels, key=lambda label: adjusted_scores.get(label, float("-inf")))
        for adjusted_scores in adjusted_scores_list
    ]
    raw_outputs = [
        json.dumps({"raw_scores": raw_scores, "adjusted_scores": adjusted_scores}, ensure_ascii=False)
        for raw_scores, adjusted_scores in zip(raw_scores_list, adjusted_scores_list)
    ]
    return best_labels, raw_outputs


def apply_harmful_bias_to_scores(raw_scores: dict[str, float]) -> dict[str, float]:
    adjusted = dict(raw_scores)
    if "有害" in adjusted and HARMFUL_LABEL_BIAS != 0.0:
        adjusted["有害"] = adjusted["有害"] + HARMFUL_LABEL_BIAS
    return adjusted


def macro_f1(confusion: dict[str, Counter], labels: list[str]) -> float:
    scores = []
    for label in labels:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in labels if other != label)
        fn = sum(confusion[label][other] for other in labels if other != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall))
    return sum(scores) / len(scores)


def resolve_eval_labels(seen_gold_labels: set[str]) -> list[str]:
    if EVAL_LABELS_ENV.strip():
        requested = [label.strip() for label in EVAL_LABELS_ENV.split(",") if label.strip()]
        normalized = [normalize_binary_label(label) for label in requested]
        return [label for label in BINARY_LABEL_SET if label in normalized]
    return [label for label in BINARY_LABEL_SET if label in seen_gold_labels]


def build_report(
    seen_gold_labels: set[str],
    confusion: dict[str, Counter],
    total: int,
    correct: int,
    invalid_predictions: int,
) -> dict[str, Any]:
    accuracy = correct / total if total else 0.0
    eval_labels = resolve_eval_labels(seen_gold_labels)
    return {
        "model_path": str(MODEL_PATH),
        "adapter_path": ADAPTER_PATH,
        "dataset_path": str(DATASET_PATH),
        "gold_label_source": "Label -> Flag, 背景->无害",
        "num_shards": NUM_SHARDS,
        "shard_index": SHARD_INDEX,
        "prompt_mode": PROMPT_MODE,
        "eval_method": EVAL_METHOD,
        "harmful_label_bias": HARMFUL_LABEL_BIAS,
        "eval_labels": eval_labels,
        "total": total,
        "correct": correct,
        "invalid_predictions": invalid_predictions,
        "accuracy": accuracy,
        "macro_f1": macro_f1(confusion, eval_labels) if eval_labels else 0.0,
        "confusion_matrix": {label: dict(confusion[label]) for label in eval_labels},
    }


def main() -> int:
    configure_warning_filters()
    if SHARD_INDEX < 0 or SHARD_INDEX >= NUM_SHARDS:
        raise ValueError(f"Invalid shard assignment: shard_index={SHARD_INDEX}, num_shards={NUM_SHARDS}")
    setup_npu_device()
    device = get_device()
    dtype = get_dtype(device)
    tokenizer, model = load_model_and_tokenizer(device=device, dtype=dtype)

    confusion: dict[str, Counter] = {label: Counter() for label in BINARY_LABEL_SET}
    total = 0
    correct = 0
    invalid_predictions = 0
    seen_gold_labels: set[str] = set()
    candidate_labels = resolve_eval_labels(set()) or list(BINARY_LABEL_SET)
    start_time = time.time()
    pending_rows: list[tuple[int, dict[str, Any], str, str]] = []

    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    PREDICTIONS_PATH.parent.mkdir(parents=True, exist_ok=True)

    with open_text_dataset(DATASET_PATH) as f, PREDICTIONS_PATH.open("w", encoding="utf-8") as pred_f:
        def flush_pending_rows() -> None:
            nonlocal total, correct, invalid_predictions, candidate_labels
            if not pending_rows:
                return

            records = [row[1] for row in pending_rows]
            if EVAL_METHOD == "choice_score":
                raw_preds, raw_outputs = batch_score_candidate_labels(
                    tokenizer=tokenizer,
                    model=model,
                    records=records,
                    device=device,
                    candidate_labels=candidate_labels,
                )
                normalized_preds = []
                for raw_pred in raw_preds:
                    pred = normalize_binary_label(raw_pred)
                    if pred not in BINARY_LABEL_SET:
                        pred = "__invalid__"
                        invalid_predictions += 1
                    normalized_preds.append(pred)
            else:
                raw_preds, raw_outputs = batch_generate_labels(
                    tokenizer=tokenizer,
                    model=model,
                    records=records,
                    device=device,
                )
                normalized_preds = []
                for raw_pred in raw_preds:
                    pred = normalize_binary_label(raw_pred)
                    if pred not in BINARY_LABEL_SET:
                        pred = "__invalid__"
                        invalid_predictions += 1
                    normalized_preds.append(pred)

            for (index, record, raw_gold, gold), raw_pred, pred, raw_output in zip(
                pending_rows, raw_preds, normalized_preds, raw_outputs
            ):
                confusion[gold][pred] += 1
                total += 1
                correct += int(pred == gold)
                pred_f.write(
                    json.dumps(
                        {
                            "line_no": index,
                            "uuid": record.get("UUID"),
                            "gold_label_source": "Label -> Flag, 背景->无害",
                            "gold_raw": raw_gold,
                            "gold": gold,
                            "pred_raw": raw_pred,
                            "pred": pred,
                            "raw_output": raw_output,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                if PROGRESS_INTERVAL > 0 and total % PROGRESS_INTERVAL == 0:
                    pred_f.flush()
                    report = build_report(seen_gold_labels, confusion, total, correct, invalid_predictions)
                    RESULT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                    elapsed = time.time() - start_time
                    print(
                        json.dumps(
                            {
                                "progress": total,
                                "accuracy": report["accuracy"],
                                "macro_f1": report["macro_f1"],
                                "elapsed_sec": round(elapsed, 2),
                            },
                            ensure_ascii=False,
                        ),
                        flush=True,
                    )

            pending_rows.clear()

        for index, line in enumerate(f, start=1):
            if MAX_SAMPLES > 0 and total >= MAX_SAMPLES:
                break
            if NUM_SHARDS > 1 and (index - 1) % NUM_SHARDS != SHARD_INDEX:
                continue
            record = json.loads(line)
            raw_gold = str(record.get("Label") or record.get("Flag") or "").strip()
            gold = normalize_binary_label(raw_gold)
            if gold not in BINARY_LABEL_SET:
                continue
            if MAX_SAMPLES > 0 and total + len(pending_rows) >= MAX_SAMPLES:
                flush_pending_rows()
                if total >= MAX_SAMPLES:
                    break
            seen_gold_labels.add(gold)
            pending_rows.append((index, record, raw_gold, gold))
            if len(pending_rows) >= BATCH_SIZE:
                flush_pending_rows()

        flush_pending_rows()

    report = build_report(seen_gold_labels, confusion, total, correct, invalid_predictions)
    RESULT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Predictions written to {PREDICTIONS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
