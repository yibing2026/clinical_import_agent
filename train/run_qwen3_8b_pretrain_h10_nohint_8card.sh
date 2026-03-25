#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

exec "${ROOT_DIR}/train/run_qwen3_8b_pretrain_8card_nohint.sh" "$@"
