#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from pathlib import Path


LABEL_HARMFUL = "有害"
LABEL_HARMLESS = "无害"
LABEL_BACKGROUND = "背景"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Rebalance binary pathogen labels in a JSONL dataset."
    )
    parser.add_argument("--input", type=Path, required=True, help="Input JSONL path.")
    parser.add_argument("--output", type=Path, required=True, help="Output JSONL path.")
    parser.add_argument(
        "--target-harmful-ratio",
        type=float,
        default=0.1,
        help="Target harmful ratio in the output dataset.",
    )
    parser.add_argument(
        "--mode",
        choices=("downsample_harmless",),
        default="downsample_harmless",
        help="Rebalancing mode.",
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    return parser.parse_args()


def normalize_label(row: dict) -> str:
    label = str(row.get("Label") or row.get("Flag") or "").strip()
    if label == LABEL_BACKGROUND:
        return LABEL_HARMLESS
    return label


def main() -> int:
    args = parse_args()
    if not 0.0 < args.target_harmful_ratio < 1.0:
        raise SystemExit("--target-harmful-ratio must be between 0 and 1.")

    harmful_rows: list[str] = []
    harmless_rows: list[str] = []
    counts = Counter()

    with args.input.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            label = normalize_label(row)
            if label == LABEL_HARMFUL:
                harmful_rows.append(line)
                counts[LABEL_HARMFUL] += 1
            elif label == LABEL_HARMLESS:
                harmless_rows.append(line)
                counts[LABEL_HARMLESS] += 1

    if not harmful_rows or not harmless_rows:
        raise SystemExit("Input dataset must contain both harmful and harmless rows.")

    rng = random.Random(args.seed)
    harmless_target = int(len(harmful_rows) * (1 - args.target_harmful_ratio) / args.target_harmful_ratio)
    harmless_target = min(harmless_target, len(harmless_rows))
    sampled_harmless = rng.sample(harmless_rows, harmless_target)

    output_rows = list(harmful_rows) + sampled_harmless
    rng.shuffle(output_rows)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as out_f:
        out_f.writelines(output_rows)

    result = {
        "input_path": str(args.input),
        "output_path": str(args.output),
        "mode": args.mode,
        "seed": args.seed,
        "target_harmful_ratio": args.target_harmful_ratio,
        "input_counts": {
            LABEL_HARMFUL: counts[LABEL_HARMFUL],
            LABEL_HARMLESS: counts[LABEL_HARMLESS],
        },
        "output_counts": {
            LABEL_HARMFUL: len(harmful_rows),
            LABEL_HARMLESS: len(sampled_harmless),
        },
        "output_total": len(output_rows),
        "output_harmful_ratio": len(harmful_rows) / len(output_rows) if output_rows else 0.0,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
