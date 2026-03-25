#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required but was not found in PATH." >&2
  exit 1
fi

MODEL_ID="${MODEL_ID:-Qwen/Qwen3.5-9B}"
MODEL_SOURCE="${MODEL_SOURCE:-modelscope}"
MODEL_DIR="${1:-${ROOT_DIR}/model/Qwen3.5-9B}"

mkdir -p "${MODEL_DIR}"

echo "[1/2] Syncing uv environment for model download"
uv sync --all-extras

echo "[2/2] Downloading ${MODEL_ID} to ${MODEL_DIR}"
uv run python infer/download_model.py \
  --model-id "${MODEL_ID}" \
  --source "${MODEL_SOURCE}" \
  --target-dir "${MODEL_DIR}"

echo "Model is available at ${MODEL_DIR}"
