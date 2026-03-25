#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

if [[ "$#" -gt 0 ]]; then
  echo "Usage: $0" >&2
  echo "This entry launches Qwen3.5-9B renjiTrain harmful10pct nohint SFT on 14 cards." >&2
  exit 1
fi

CONFIG_FILE="${CONFIG_FILE:-${ROOT_DIR}/train/config/qwen35_9b_renji_label_harmful10pct_nohint.env}"

export CONFIG_FILE

exec "${ROOT_DIR}/train/train_qwen35_9b_npu.sh"
