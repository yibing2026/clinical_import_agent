#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

if [[ "$#" -gt 0 ]]; then
  echo "Usage: $0" >&2
  echo "This entry launches Qwen3-8B pretrain renjiTrain SFT on 8 cards without initial-judgement hint." >&2
  exit 1
fi

CONFIG_FILE="${CONFIG_FILE:-${ROOT_DIR}/train/config/qwen3_8b_pretrain_renji_swift_8card_harmful10pct_nohint.env}"

export CONFIG_FILE

exec "${ROOT_DIR}/train/train_qwen3_8b_pretrain_swift.sh"
