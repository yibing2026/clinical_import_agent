#!/usr/bin/env python3

from __future__ import annotations

import sys


def main() -> int:
    try:
        import torch_npu  # noqa: F401
    except Exception as exc:  # pragma: no cover - runtime environment dependent
        print(f"Failed to import torch_npu before swift startup: {exc}", file=sys.stderr)
        raise

    from swift.cli.utils import try_use_single_device_mode
    from swift.llm import sft_main
    from swift.ray import try_init_ray

    try_use_single_device_mode()
    try_init_ray()
    sft_main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
