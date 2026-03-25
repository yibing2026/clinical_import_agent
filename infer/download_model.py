#!/usr/bin/env python3
"""Download Qwen-family models into the local model directory."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL_ID = "Qwen/Qwen3.5-9B"
DEFAULT_TARGET_DIR = PROJECT_ROOT / "model" / "Qwen3.5-9B"
DEFAULT_SOURCE = "modelscope"
DEFAULT_REVISIONS = {
    "huggingface": "main",
    "modelscope": "master",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download a Qwen model for PMAID.")
    parser.add_argument(
        "--model-id",
        default=DEFAULT_MODEL_ID,
        help="Model identifier, for example Qwen/Qwen3.5-9B.",
    )
    parser.add_argument(
        "--target-dir",
        default=str(DEFAULT_TARGET_DIR),
        help="Local directory where the model files will be stored.",
    )
    parser.add_argument(
        "--source",
        choices=("huggingface", "modelscope"),
        default=DEFAULT_SOURCE,
        help="Download source.",
    )
    parser.add_argument(
        "--revision",
        default=None,
        help="Model revision or branch name. Defaults to a source-specific value.",
    )
    return parser.parse_args()


def download_from_huggingface(model_id: str, target_dir: Path, revision: str) -> None:
    from huggingface_hub import snapshot_download

    snapshot_download(
        repo_id=model_id,
        revision=revision,
        local_dir=str(target_dir),
        resume_download=True,
    )


def download_from_modelscope(model_id: str, target_dir: Path, revision: str) -> None:
    from modelscope.hub.snapshot_download import snapshot_download

    snapshot_download(
        model_id=model_id,
        local_dir=str(target_dir),
        revision=revision,
    )


def validate_download(target_dir: Path) -> list[str]:
    required_files = [
        target_dir / "config.json",
        target_dir / "tokenizer_config.json",
    ]
    return [str(path) for path in required_files if not path.exists()]


def main() -> int:
    args = parse_args()
    target_dir = Path(args.target_dir).expanduser().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    revision = args.revision or DEFAULT_REVISIONS[args.source]

    print(f"Downloading {args.model_id} from {args.source} ({revision}) into {target_dir}")

    try:
        if args.source == "huggingface":
            download_from_huggingface(args.model_id, target_dir, revision)
        else:
            download_from_modelscope(args.model_id, target_dir, revision)
    except Exception as exc:
        print(f"Download failed: {exc}", file=sys.stderr)
        return 1

    missing = validate_download(target_dir)
    if missing:
        print("Download finished, but some expected files are missing:", file=sys.stderr)
        for path in missing:
            print(f"  - {path}", file=sys.stderr)
        return 2

    print("Download completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
