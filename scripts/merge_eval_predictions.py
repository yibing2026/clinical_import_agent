#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


LABEL_SET = ("无害", "有害")
LABEL_NORMALIZATION = {"背景": "无害", "无害": "无害", "有害": "有害"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Merge sharded eval prediction files and build a final eval report."
    )
    parser.add_argument(
        "--inputs",
        type=Path,
        nargs="+",
        required=True,
        help="Shard prediction JSONL files.",
    )
    parser.add_argument(
        "--output-predictions",
        type=Path,
        required=True,
        help="Merged prediction JSONL path.",
    )
    parser.add_argument(
        "--output-report",
        type=Path,
        required=True,
        help="Merged eval report JSON path.",
    )
    parser.add_argument("--model-path", default="", help="Model path to include in report.")
    parser.add_argument("--adapter-path", default="", help="Adapter path to include in report.")
    parser.add_argument("--dataset-path", default="", help="Dataset path to include in report.")
    parser.add_argument("--prompt-mode", default="label_only", help="Prompt mode to include in report.")
    parser.add_argument("--eval-method", default="choice_score", help="Eval method to include in report.")
    parser.add_argument(
        "--eval-labels",
        default="无害,有害",
        help="Comma-separated label order for report confusion matrix.",
    )
    return parser.parse_args()


def macro_f1(confusion: dict[str, Counter], labels: list[str]) -> float:
    scores = []
    for label in labels:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in labels if other != label)
        fn = sum(confusion[label][other] for other in labels if other != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall))
    return sum(scores) / len(scores) if scores else 0.0


def normalize_binary_label(label: str) -> str:
    return LABEL_NORMALIZATION.get(str(label or "").strip(), str(label or "").strip())


def main() -> int:
    args = parse_args()
    merged_rows: dict[int, dict[str, Any]] = {}

    for path in args.inputs:
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                row = json.loads(line)
                line_no = int(row.get("line_no") or 0)
                if line_no <= 0:
                    continue
                merged_rows[line_no] = row

    ordered_rows = [merged_rows[key] for key in sorted(merged_rows)]

    confusion: dict[str, Counter] = {label: Counter() for label in LABEL_SET}
    seen_gold_labels: set[str] = set()
    invalid_predictions = 0
    correct = 0
    total = 0

    args.output_predictions.parent.mkdir(parents=True, exist_ok=True)
    with args.output_predictions.open("w", encoding="utf-8") as out_f:
        for row in ordered_rows:
            raw_gold = str(row.get("gold_raw") or row.get("gold") or "").strip()
            raw_pred = str(row.get("pred_raw") or row.get("pred") or "").strip()
            gold = normalize_binary_label(raw_gold)
            pred = normalize_binary_label(raw_pred)
            if gold not in LABEL_SET:
                continue
            row["gold_raw"] = raw_gold
            row["pred_raw"] = raw_pred
            row["gold"] = gold
            row["pred"] = pred
            row["gold_label_source"] = "Label -> Flag, 背景->无害"
            seen_gold_labels.add(gold)
            if pred not in LABEL_SET:
                invalid_predictions += 1
            confusion[gold][pred] += 1
            total += 1
            correct += int(pred == gold)
            out_f.write(json.dumps(row, ensure_ascii=False) + "\n")

    eval_labels = [label.strip() for label in args.eval_labels.split(",") if label.strip()]
    eval_labels = [label for label in eval_labels if label in LABEL_SET and label in seen_gold_labels]
    report = {
        "model_path": args.model_path,
        "adapter_path": args.adapter_path,
        "dataset_path": args.dataset_path,
        "gold_label_source": "Label -> Flag, 背景->无害",
        "prompt_mode": args.prompt_mode,
        "eval_method": args.eval_method,
        "eval_labels": eval_labels,
        "total": total,
        "correct": correct,
        "invalid_predictions": invalid_predictions,
        "accuracy": correct / total if total else 0.0,
        "macro_f1": macro_f1(confusion, eval_labels),
        "confusion_matrix": {label: dict(confusion[label]) for label in eval_labels},
        "merged_shards": [str(path) for path in args.inputs],
    }
    args.output_report.parent.mkdir(parents=True, exist_ok=True)
    args.output_report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
