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
from transformers import AutoTokenizer, Qwen3_5ForConditionalGeneration

from train.qwen35_formats import LABEL_SET, build_prompt_and_target, extract_label


ROOT_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = Path(os.environ.get("MODEL_PATH", ROOT_DIR / "model" / "Qwen3.5-9B"))
ADAPTER_PATH = os.environ.get("ADAPTER_PATH", "")
DATASET_PATH = Path(os.environ.get("DATASET_PATH", ROOT_DIR / "data" / "renjiTestLinchuangMianyi.jsonl.gz"))
RESULT_PATH = Path(os.environ.get("RESULT_PATH", ROOT_DIR / "infer" / "output" / "qwen35_eval_report.json"))
PREDICTIONS_PATH = Path(os.environ.get("PREDICTIONS_PATH", ROOT_DIR / "infer" / "output" / "qwen35_eval_predictions.jsonl"))
TORCH_DTYPE_NAME = os.environ.get("TORCH_DTYPE", "float16")
MAX_NEW_TOKENS = int(os.environ.get("MAX_NEW_TOKENS", "256"))
MAX_SAMPLES = int(os.environ.get("MAX_SAMPLES", "0"))
PROMPT_MODE = os.environ.get("PROMPT_MODE", "label_only")
EVAL_LABELS_ENV = os.environ.get("EVAL_LABELS", "")
EVAL_METHOD = os.environ.get("EVAL_METHOD", "generate")
PROGRESS_INTERVAL = int(os.environ.get("PROGRESS_INTERVAL", "1000"))
MODEL_LOAD_MODE = os.environ.get("MODEL_LOAD_MODE", "direct_device")
NUM_SHARDS = max(1, int(os.environ.get("NUM_SHARDS", "1")))
SHARD_INDEX = int(os.environ.get("SHARD_INDEX", "0"))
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
    if TORCH_DTYPE_NAME == "float32":
        return torch.float32
    if device == "cpu":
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


def load_model_and_processor(device: str, dtype: torch.dtype) -> tuple[Any, Any]:
    processor = AutoTokenizer.from_pretrained(str(MODEL_PATH), trust_remote_code=True)
    load_kwargs = {
        "trust_remote_code": True,
        "torch_dtype": dtype,
        "attn_implementation": "eager",
    }

    if MODEL_LOAD_MODE == "direct_device" and device != "cpu":
        load_kwargs["device_map"] = {"": device}
        load_kwargs["low_cpu_mem_usage"] = True

    model = Qwen3_5ForConditionalGeneration.from_pretrained(
        str(MODEL_PATH),
        **load_kwargs,
    )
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
    return processor, model


def open_text_dataset(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open("r", encoding="utf-8")


def generate_label(processor: Any, model: Any, record: dict[str, Any], device: str) -> tuple[str, str]:
    prompt_messages, _ = build_prompt_and_target(record["messages"], supervision_mode=PROMPT_MODE, constrain_output=True)
    inputs = processor.apply_chat_template(
        prompt_messages,
        tokenize=True,
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt",
    )
    inputs = move_to_device(inputs, device)

    with torch.no_grad():
        generated_ids = model.generate(
            **inputs,
            max_new_tokens=MAX_NEW_TOKENS,
            do_sample=False,
        )

    trimmed = [out_ids[len(in_ids) :] for in_ids, out_ids in zip(inputs["input_ids"], generated_ids)]
    output_text = processor.batch_decode(
        trimmed,
        skip_special_tokens=True,
        clean_up_tokenization_spaces=False,
    )[0]
    return extract_label(output_text), output_text


def score_candidate_labels(
    processor: Any,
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
    prompt_inputs = processor.apply_chat_template(
        prompt_messages,
        tokenize=True,
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt",
    )
    prompt_len = prompt_inputs["input_ids"].shape[-1]

    best_label = candidate_labels[0]
    best_score = float("-inf")
    raw_scores: dict[str, float] = {}

    for candidate_label in candidate_labels:
        full_messages = [
            *prompt_messages,
            {"role": "assistant", "content": [{"type": "text", "text": candidate_label}]},
        ]
        full_inputs = processor.apply_chat_template(
            full_messages,
            tokenize=True,
            add_generation_prompt=False,
            return_dict=True,
            return_tensors="pt",
        )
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
            gathered = torch.gather(
                token_log_probs,
                dim=-1,
                index=target_ids.unsqueeze(-1),
            ).squeeze(-1)
            candidate_log_probs = gathered[:, prompt_len - 1 :]
            score = candidate_log_probs.mean().item()

        raw_scores[candidate_label] = score
        if score > best_score:
            best_score = score
            best_label = candidate_label

    return best_label, json.dumps(raw_scores, ensure_ascii=False)


def macro_f1(confusion: dict[str, Counter], labels: list[str]) -> float:
    scores = []
    for label in labels:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in labels if other != label)
        fn = sum(confusion[label][other] for other in labels if other != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        if precision + recall == 0:
            scores.append(0.0)
        else:
            scores.append(2 * precision * recall / (precision + recall))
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
    processor, model = load_model_and_processor(device=device, dtype=dtype)

    confusion: dict[str, Counter] = {label: Counter() for label in BINARY_LABEL_SET}
    total = 0
    correct = 0
    invalid_predictions = 0
    seen_gold_labels: set[str] = set()
    configured_eval_labels = resolve_eval_labels(set())
    candidate_labels = configured_eval_labels if configured_eval_labels else list(BINARY_LABEL_SET)
    start_time = time.time()

    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    PREDICTIONS_PATH.parent.mkdir(parents=True, exist_ok=True)

    with open_text_dataset(DATASET_PATH) as f, PREDICTIONS_PATH.open(
        "w", encoding="utf-8"
    ) as pred_f:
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
            seen_gold_labels.add(gold)
            if EVAL_METHOD == "choice_score":
                pred, raw_output = score_candidate_labels(
                    processor=processor,
                    model=model,
                    record=record,
                    device=device,
                    candidate_labels=candidate_labels,
                )
                raw_pred = pred
            else:
                raw_pred, raw_output = generate_label(
                    processor=processor, model=model, record=record, device=device
                )
                pred = normalize_binary_label(raw_pred)
                if pred not in BINARY_LABEL_SET:
                    pred = "__invalid__"
                    invalid_predictions += 1
            if EVAL_METHOD == "choice_score":
                pred = normalize_binary_label(pred)
                if pred not in BINARY_LABEL_SET:
                    pred = "__invalid__"
                    invalid_predictions += 1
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
                report = build_report(
                    seen_gold_labels=seen_gold_labels,
                    confusion=confusion,
                    total=total,
                    correct=correct,
                    invalid_predictions=invalid_predictions,
                )
                RESULT_PATH.write_text(
                    json.dumps(report, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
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

    report = build_report(
        seen_gold_labels=seen_gold_labels,
        confusion=confusion,
        total=total,
        correct=correct,
        invalid_predictions=invalid_predictions,
    )
    RESULT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Predictions written to {PREDICTIONS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
