#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


LABEL_HARMFUL = "有害"
LABEL_HARMLESS = "无害"
LABEL_BACKGROUND = "背景"
LABEL_NORMALIZATION = {
    LABEL_HARMFUL: LABEL_HARMFUL,
    LABEL_HARMLESS: LABEL_HARMLESS,
    LABEL_BACKGROUND: LABEL_HARMLESS,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compute pathogen-level and case-level benchmark metrics from prediction JSONL."
    )
    parser.add_argument(
        "--predictions",
        type=Path,
        required=True,
        help="Prediction JSONL with fields: uuid, gold, pred.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional output JSON path.",
    )
    return parser.parse_args()


def safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def normalize_binary_label(label: str) -> str:
    return LABEL_NORMALIZATION.get(str(label or "").strip(), str(label or "").strip())


def main() -> int:
    args = parse_args()

    total = 0
    pathogen_correct = 0
    pathogen_gold_counts = Counter()
    pathogen_tp = Counter()
    invalid_predictions = 0
    gold_label_sources = Counter()

    case_rows: dict[str, list[dict[str, str]]] = defaultdict(list)

    with args.predictions.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            uuid = str(row.get("uuid") or "").strip()
            raw_gold = str(row.get("gold_raw") or row.get("gold") or "").strip()
            raw_pred = str(row.get("pred_raw") or row.get("pred") or "").strip()
            gold_label_source = str(row.get("gold_label_source") or "").strip()
            gold = normalize_binary_label(raw_gold)
            pred = normalize_binary_label(raw_pred)
            if gold not in {LABEL_HARMFUL, LABEL_HARMLESS}:
                continue
            if gold_label_source:
                gold_label_sources[gold_label_source] += 1

            total += 1
            pathogen_gold_counts[gold] += 1
            if pred not in {LABEL_HARMFUL, LABEL_HARMLESS}:
                invalid_predictions += 1
            elif gold == pred:
                pathogen_correct += 1
                pathogen_tp[gold] += 1

            case_rows[uuid].append({"gold": gold, "pred": pred})

    pathogen_accuracy = safe_div(pathogen_correct, total)
    harmful_pathogen_recall = safe_div(
        pathogen_tp[LABEL_HARMFUL], pathogen_gold_counts[LABEL_HARMFUL]
    )
    harmless_pathogen_recall = safe_div(
        pathogen_tp[LABEL_HARMLESS], pathogen_gold_counts[LABEL_HARMLESS]
    )

    case_total = 0
    case_correct = 0
    harmful_case_total = 0
    harmful_case_hit = 0
    harmless_case_total = 0
    harmless_case_hit = 0
    harmful_case_all_recalled = 0

    for uuid, rows in case_rows.items():
        if not uuid:
            continue
        case_total += 1
        gold_case_harmful = any(row["gold"] == LABEL_HARMFUL for row in rows)
        pred_case_harmful = any(row["pred"] == LABEL_HARMFUL for row in rows)

        if gold_case_harmful == pred_case_harmful:
            case_correct += 1

        if gold_case_harmful:
            harmful_case_total += 1
            if pred_case_harmful:
                harmful_case_hit += 1
            if all(
                row["pred"] == LABEL_HARMFUL
                for row in rows
                if row["gold"] == LABEL_HARMFUL
            ):
                harmful_case_all_recalled += 1
        else:
            harmless_case_total += 1
            if not pred_case_harmful:
                harmless_case_hit += 1

    notes: list[str] = []
    if pathogen_gold_counts[LABEL_HARMFUL] == 0:
        notes.append("No harmful pathogen gold samples; harmful pathogen recall is undefined and reported as 0.0.")
    if pathogen_gold_counts[LABEL_HARMLESS] == 0:
        notes.append("No harmless pathogen gold samples; harmless pathogen recall is undefined and reported as 0.0.")
    if harmful_case_total == 0:
        notes.append("No harmful cases under the current case definition; harmful case metrics are undefined and reported as 0.0.")
    if harmless_case_total == 0:
        notes.append("No harmless cases under the current case definition; harmless case recall is undefined and reported as 0.0.")

    result: dict[str, Any] = {
        "predictions_path": str(args.predictions),
        "gold_label_source": gold_label_sources.most_common(1)[0][0] if gold_label_sources else "",
        "pathogen_total": total,
        "case_total": case_total,
        "invalid_predictions": invalid_predictions,
        "accuracy_pathogen": pathogen_accuracy,
        "harmful_recall_pathogen": harmful_pathogen_recall,
        "harmless_recall_pathogen": harmless_pathogen_recall,
        "accuracy_case": safe_div(case_correct, case_total),
        "harmful_recall_case": safe_div(harmful_case_hit, harmful_case_total),
        "harmless_recall_case": safe_div(harmless_case_hit, harmless_case_total),
        "harmful_all_recall_case_ratio": safe_div(
            harmful_case_all_recalled, harmful_case_total
        ),
        "counts": {
            "pathogen_gold_harmful": pathogen_gold_counts[LABEL_HARMFUL],
            "pathogen_gold_harmless": pathogen_gold_counts[LABEL_HARMLESS],
            "case_gold_harmful": harmful_case_total,
            "case_gold_harmless": harmless_case_total,
        },
        "notes": notes,
        "table": {
            "准确率 - 病原": pathogen_accuracy,
            "有害召回 - 病原": harmful_pathogen_recall,
            "无害召回 - 病原": harmless_pathogen_recall,
            "准确率 - 病例": safe_div(case_correct, case_total),
            "有害召回 - 病例": safe_div(harmful_case_hit, harmful_case_total),
            "无害召回 - 病例": safe_div(harmless_case_hit, harmless_case_total),
            "有害全部召回病例比例": safe_div(
                harmful_case_all_recalled, harmful_case_total
            ),
        },
    }

    if args.output is not None:
        args.output.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
