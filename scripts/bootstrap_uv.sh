#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required but was not found in PATH." >&2
  exit 1
fi

echo "[1/3] Syncing uv environment"
uv sync --extra download --extra nlp --extra app --extra swift

if [[ "${INSTALL_TORCH:-0}" == "1" ]]; then
  echo "[2/3] Installing PyTorch via uv pip"
  uv pip install torch torchvision torchaudio --index-url "${TORCH_INDEX_URL:-https://download.pytorch.org/whl/cu130}"
else
  echo "[2/3] Skipping PyTorch installation (set INSTALL_TORCH=1 to enable)"
fi

echo "[3/3] Preparing project directories"
mkdir -p \
  data \
  data/splits \
  infer/checkpoint \
  infer/output \
  model \
  train/logs

echo "uv environment is ready."
