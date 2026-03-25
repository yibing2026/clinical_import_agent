#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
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
        description="Tune a harmful-label score bias from prediction JSONL."
    )
    parser.add_argument("--predictions", type=Path, required=True, help="Prediction JSONL with raw_output scores.")
    parser.add_argument("--output", type=Path, default=None, help="Optional output JSON path.")
    parser.add_argument("--bias-start", type=float, default=-0.5, help="Bias search start.")
    parser.add_argument("--bias-end", type=float, default=1.0, help="Bias search end.")
    parser.add_argument("--bias-step", type=float, default=0.01, help="Bias search step.")
    parser.add_argument(
        "--max-accuracy-drop",
        type=float,
        default=0.002,
        help="Maximum allowed absolute accuracy drop versus baseline when selecting the best bias.",
    )
    return parser.parse_args()


def normalize_binary_label(label: str) -> str:
    return LABEL_NORMALIZATION.get(str(label or "").strip(), str(label or "").strip())


def safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def parse_score_payload(raw_output: str) -> dict[str, float]:
    try:
        payload = json.loads(raw_output)
    except Exception:
        return {}
    if isinstance(payload, dict) and "raw_scores" in payload and isinstance(payload["raw_scores"], dict):
        source = payload["raw_scores"]
    else:
        source = payload
    scores: dict[str, float] = {}
    for label in (LABEL_HARMLESS, LABEL_HARMFUL):
        value = source.get(label) if isinstance(source, dict) else None
        if isinstance(value, (int, float)):
            scores[label] = float(value)
    return scores


def evaluate_bias(rows: list[dict[str, Any]], bias: float) -> dict[str, float]:
    total = 0
    correct = 0
    harmful_gold = 0
    harmless_gold = 0
    harmful_tp = 0
    harmless_tp = 0

    for row in rows:
        gold = row["gold"]
        scores = row["scores"]
        pred = LABEL_HARMFUL if scores[LABEL_HARMFUL] + bias > scores[LABEL_HARMLESS] else LABEL_HARMLESS
        total += 1
        correct += int(pred == gold)
        if gold == LABEL_HARMFUL:
            harmful_gold += 1
            harmful_tp += int(pred == gold)
        elif gold == LABEL_HARMLESS:
            harmless_gold += 1
            harmless_tp += int(pred == gold)

    return {
        "bias": bias,
        "accuracy_pathogen": safe_div(correct, total),
        "harmful_recall_pathogen": safe_div(harmful_tp, harmful_gold),
        "harmless_recall_pathogen": safe_div(harmless_tp, harmless_gold),
        "pathogen_total": total,
        "pathogen_gold_harmful": harmful_gold,
        "pathogen_gold_harmless": harmless_gold,
    }


def main() -> int:
    args = parse_args()

    rows: list[dict[str, Any]] = []
    with args.predictions.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            gold = normalize_binary_label(row.get("gold_raw") or row.get("gold") or "")
            if gold not in {LABEL_HARMFUL, LABEL_HARMLESS}:
                continue
            scores = parse_score_payload(str(row.get("raw_output") or ""))
            if LABEL_HARMFUL not in scores or LABEL_HARMLESS not in scores:
                continue
            rows.append({"gold": gold, "scores": scores})

    if not rows:
        raise SystemExit("No usable rows with raw scores were found.")

    baseline = evaluate_bias(rows, bias=0.0)
    min_accuracy = baseline["accuracy_pathogen"] - args.max_accuracy_drop

    candidates: list[dict[str, float]] = []
    current = args.bias_start
    while current <= args.bias_end + 1e-12:
        result = evaluate_bias(rows, bias=round(current, 10))
        if result["accuracy_pathogen"] >= min_accuracy:
            candidates.append(result)
        current += args.bias_step

    if not candidates:
        candidates = [baseline]

    best = max(
        candidates,
        key=lambda item: (
            item["harmful_recall_pathogen"],
            item["accuracy_pathogen"],
            item["harmless_recall_pathogen"],
            -abs(item["bias"]),
        ),
    )

    result: dict[str, Any] = {
        "predictions_path": str(args.predictions),
        "baseline": baseline,
        "selection": {
            "max_accuracy_drop": args.max_accuracy_drop,
            "min_accuracy_pathogen": min_accuracy,
        },
        "recommended": best,
        "searched_candidates": len(candidates),
    }

    if args.output is not None:
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
