#!/usr/bin/env python3

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any


LABEL_NORMALIZATION = {
    "背景": "无害",
    "无害": "无害",
    "有害": "有害",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Rewrite prediction gold labels from the source dataset without rerunning inference."
    )
    parser.add_argument("--predictions", type=Path, required=True, help="Prediction JSONL path.")
    parser.add_argument("--dataset", type=Path, required=True, help="Source dataset JSONL or JSONL.GZ path.")
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Output JSONL path with rewritten gold labels.",
    )
    parser.add_argument(
        "--gold-fields",
        default="Flag,Label",
        help="Comma-separated field priority for gold labels. Default: Flag,Label",
    )
    parser.add_argument(
        "--normalize-background",
        action="store_true",
        help="Map 背景 to 无害 in both gold and pred fields.",
    )
    return parser.parse_args()


def open_text(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open("r", encoding="utf-8")


def normalize_label(label: str, normalize_background: bool) -> str:
    text = str(label or "").strip()
    if normalize_background:
        return LABEL_NORMALIZATION.get(text, text)
    return text


def resolve_gold(record: dict[str, Any], fields: list[str], normalize_background: bool) -> tuple[str, str]:
    for field in fields:
        value = str(record.get(field) or "").strip()
        if value:
            return value, normalize_label(value, normalize_background)
    return "", ""


def main() -> int:
    args = parse_args()
    gold_fields = [field.strip() for field in args.gold_fields.split(",") if field.strip()]
    dataset_rows: dict[int, dict[str, Any]] = {}

    with open_text(args.dataset) as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue
            dataset_rows[line_no] = json.loads(line)

    args.output.parent.mkdir(parents=True, exist_ok=True)

    rewritten = 0
    missing = 0
    with args.predictions.open("r", encoding="utf-8") as src, args.output.open("w", encoding="utf-8") as out:
        for line in src:
            if not line.strip():
                continue
            row = json.loads(line)
            line_no = int(row.get("line_no") or 0)
            source = dataset_rows.get(line_no)
            if source is None:
                missing += 1
                continue

            gold_raw, gold = resolve_gold(source, gold_fields, args.normalize_background)
            pred_raw = str(row.get("pred_raw") or row.get("pred") or "").strip()
            pred = normalize_label(pred_raw, args.normalize_background)

            row["gold_raw"] = gold_raw
            row["gold"] = gold
            row["pred_raw"] = pred_raw
            row["pred"] = pred
            row["gold_label_source"] = ",".join(gold_fields)
            if args.normalize_background:
                row["gold_label_source"] += " + 背景->无害"

            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            rewritten += 1

    print(
        json.dumps(
            {
                "predictions": str(args.predictions),
                "dataset": str(args.dataset),
                "output": str(args.output),
                "gold_fields": gold_fields,
                "normalize_background": args.normalize_background,
                "rewritten": rewritten,
                "missing_dataset_rows": missing,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
