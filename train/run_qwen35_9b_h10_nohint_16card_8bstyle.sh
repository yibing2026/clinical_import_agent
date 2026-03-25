#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

exec "${ROOT_DIR}/train/run_qwen35_16card_harmful10pct_nohint_8bstyle.sh" "$@"
