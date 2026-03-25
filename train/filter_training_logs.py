#!/usr/bin/env python3

from __future__ import annotations

import re
import sys


DROP_PATTERNS = [
    re.compile(r"owner does not match the current owner"),
    re.compile(r"'torch\.distributed\.run' found in sys\.modules"),
    re.compile(r"Setting OMP_NUM_THREADS environment variable"),
    re.compile(r"The fast path is not available because one of the required library is not installed"),
    re.compile(r"To install follow https://github\.com/fla-org/flash-linear-attention"),
    re.compile(r"`use_cache=True` is incompatible with gradient checkpointing"),
    re.compile(r"Cannot create tensor with interal format while allow_internel_format=False"),
    re.compile(r"compiler_depend\.ts:335"),
]


def should_drop(line: str) -> bool:
    return any(pattern.search(line) for pattern in DROP_PATTERNS)


def main() -> int:
    last_emitted = None
    repeat_count = 0

    for raw_line in sys.stdin:
        line = raw_line.rstrip("\n")
        if should_drop(line):
            continue

        if line == last_emitted:
            repeat_count += 1
            continue

        if repeat_count > 0 and last_emitted is not None:
            sys.stdout.write(f"[previous line repeated {repeat_count} times]\n")
            sys.stdout.flush()
            repeat_count = 0

        sys.stdout.write(raw_line)
        sys.stdout.flush()
        last_emitted = line

    if repeat_count > 0 and last_emitted is not None:
        sys.stdout.write(f"[previous line repeated {repeat_count} times]\n")
        sys.stdout.flush()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
