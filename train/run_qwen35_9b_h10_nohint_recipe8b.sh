#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

if [[ "$#" -gt 0 ]]; then
  echo "Usage: $0" >&2
  echo "This entry launches Qwen3.5-9B harmful10pct nohint SFT on 16 cards with the 8B-style recipe." >&2
  exit 1
fi

CONFIG_FILE="${CONFIG_FILE:-${ROOT_DIR}/train/config/qwen35_9b_h10_nohint_recipe8b.env}"

export CONFIG_FILE

exec "${ROOT_DIR}/train/train_qwen35_9b_npu.sh"
