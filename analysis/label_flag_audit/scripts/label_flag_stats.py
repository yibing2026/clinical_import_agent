#!/usr/bin/env python3

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Summarize Label/Flag distributions and conflicts from JSONL/JSONL.GZ datasets."
    )
    parser.add_argument("inputs", nargs="+", type=Path, help="Dataset paths.")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON output path.")
    return parser.parse_args()


def open_text(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open("r", encoding="utf-8")


def ratio(count: int, total: int) -> float:
    return count / total if total else 0.0


def summarize(path: Path) -> dict[str, Any]:
    label_counts = Counter()
    flag_counts = Counter()
    pair_counts = Counter()
    total = 0
    mismatch = 0

    with open_text(path) as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            label = str(row.get("Label") or "").strip()
            flag = str(row.get("Flag") or "").strip()
            total += 1
            label_counts[label] += 1
            flag_counts[flag] += 1
            pair_counts[(label, flag)] += 1
            if label != flag:
                mismatch += 1

    return {
        "path": str(path),
        "total": total,
        "label_counts": dict(label_counts),
        "label_ratios": {key: ratio(value, total) for key, value in label_counts.items()},
        "flag_counts": dict(flag_counts),
        "flag_ratios": {key: ratio(value, total) for key, value in flag_counts.items()},
        "mismatch": mismatch,
        "mismatch_ratio": ratio(mismatch, total),
        "top_pairs": [
            {"label": label, "flag": flag, "count": count, "ratio": ratio(count, total)}
            for (label, flag), count in pair_counts.most_common(10)
        ],
    }


def main() -> int:
    args = parse_args()
    summaries = [summarize(path) for path in args.inputs]
    result = {"datasets": summaries}
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
