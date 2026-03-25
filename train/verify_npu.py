#!/usr/bin/env python3

from __future__ import annotations

import sys


def main() -> int:
    import torch

    print(f"torch={torch.__version__}")

    try:
        import torch_npu  # noqa: F401
    except Exception as exc:
        print(f"torch_npu import failed: {exc}", file=sys.stderr)
        return 1

    if not hasattr(torch, "npu"):
        print("torch.npu attribute is missing", file=sys.stderr)
        return 1

    available = torch.npu.is_available()
    count = torch.npu.device_count()
    print(f"npu_available={available}")
    print(f"npu_count={count}")
    return 0 if available and count > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
