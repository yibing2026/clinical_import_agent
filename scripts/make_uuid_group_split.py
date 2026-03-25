#!/usr/bin/env python3

from __future__ import annotations

import argparse
import gzip
import json
import random
from collections import Counter, defaultdict
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a UUID-grouped train/dev split from JSONL or JSONL.GZ data."
    )
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--train-output", type=Path, required=True)
    parser.add_argument("--dev-output", type=Path, required=True)
    parser.add_argument("--dev-ratio", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def open_text_dataset(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open("r", encoding="utf-8")


def main() -> int:
    args = parse_args()
    rng = random.Random(args.seed)

    groups: dict[str, list[str]] = defaultdict(list)
    group_labels: dict[str, Counter] = defaultdict(Counter)

    with open_text_dataset(args.input) as f:
        for line in f:
            if not line.strip():
                continue
            record = json.loads(line)
            uuid = str(record.get("UUID") or "").strip()
            if not uuid:
                continue
            label = str(record.get("Label") or record.get("Flag") or "").strip()
            groups[uuid].append(line)
            if label:
                group_labels[uuid][label] += 1

    group_ids = list(groups.keys())
    rng.shuffle(group_ids)

    total_label_counts = Counter()
    for uuid in group_ids:
        total_label_counts.update(group_labels[uuid])
    target_dev_label_counts = Counter(
        {label: round(count * args.dev_ratio) for label, count in total_label_counts.items()}
    )
    target_dev_uuid = max(1, round(len(group_ids) * args.dev_ratio))

    dev_ids: set[str] = set()
    dev_label_counts = Counter()

    # Greedy UUID assignment to keep label mix roughly stable while preventing UUID leakage.
    for uuid in sorted(
        group_ids,
        key=lambda item: (
            -sum(group_labels[item].values()),
            -max(group_labels[item].values()) if group_labels[item] else 0,
            item,
        ),
    ):
        if len(dev_ids) >= target_dev_uuid:
            continue

        benefit = 0
        for label, count in group_labels[uuid].items():
            remaining = target_dev_label_counts[label] - dev_label_counts[label]
            benefit += min(count, max(remaining, 0))

        remaining_groups = len(group_ids) - len(dev_ids)
        force_pick = remaining_groups <= 1 and not dev_ids
        if benefit > 0 or force_pick:
            dev_ids.add(uuid)
            dev_label_counts.update(group_labels[uuid])

    if not dev_ids:
        first_uuid = group_ids[0]
        dev_ids.add(first_uuid)
        dev_label_counts.update(group_labels[first_uuid])

    train_lines: list[str] = []
    dev_lines: list[str] = []
    train_label_counts = Counter()

    for uuid, lines in groups.items():
        if uuid in dev_ids:
            dev_lines.extend(lines)
        else:
            train_lines.extend(lines)
            train_label_counts.update(group_labels[uuid])

    rng.shuffle(train_lines)
    rng.shuffle(dev_lines)

    args.train_output.parent.mkdir(parents=True, exist_ok=True)
    args.dev_output.parent.mkdir(parents=True, exist_ok=True)
    args.train_output.write_text("".join(train_lines), encoding="utf-8")
    args.dev_output.write_text("".join(dev_lines), encoding="utf-8")

    summary = {
        "input": str(args.input),
        "total_uuid": len(group_ids),
        "train_uuid": len(group_ids) - len(dev_ids),
        "dev_uuid": len(dev_ids),
        "train_records": len(train_lines),
        "dev_records": len(dev_lines),
        "train_label_counts": dict(train_label_counts),
        "dev_label_counts": dict(dev_label_counts),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
