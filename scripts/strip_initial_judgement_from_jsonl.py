#!/usr/bin/env python3

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Remove assistant messages that leak an initial judgement from a JSONL dataset."
    )
    parser.add_argument("--input", type=Path, required=True, help="Input JSONL or JSONL.GZ path.")
    parser.add_argument("--output", type=Path, required=True, help="Output JSONL or JSONL.GZ path.")
    parser.add_argument(
        "--substring",
        default="初步判断",
        help="Drop assistant messages whose content contains this substring.",
    )
    return parser.parse_args()


def open_reader(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open("r", encoding="utf-8")


def open_writer(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".gz":
        return gzip.open(path, "wt", encoding="utf-8")
    return path.open("w", encoding="utf-8")


def main() -> int:
    args = parse_args()

    rows = 0
    removed_messages = 0
    changed_rows = 0

    with open_reader(args.input) as reader, open_writer(args.output) as writer:
        for line in reader:
            if not line.strip():
                continue
            row = json.loads(line)
            messages = row.get("messages") or []
            filtered_messages = []
            row_removed = 0
            for message in messages:
                content = str(message.get("content") or "")
                if message.get("role") == "assistant" and args.substring in content:
                    removed_messages += 1
                    row_removed += 1
                    continue
                filtered_messages.append(message)

            if row_removed:
                changed_rows += 1
            row["messages"] = filtered_messages
            writer.write(json.dumps(row, ensure_ascii=False) + "\n")
            rows += 1

    print(
        json.dumps(
            {
                "input_path": str(args.input),
                "output_path": str(args.output),
                "substring": args.substring,
                "rows": rows,
                "changed_rows": changed_rows,
                "removed_messages": removed_messages,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
