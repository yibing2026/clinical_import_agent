#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

BASE_MODEL_CONFIG="${ROOT_DIR}/train/config/base_model.env"
CONFIG_FILE="${CONFIG_FILE:-${ROOT_DIR}/train/config/ascend_910.env}"

if [[ -f "${BASE_MODEL_CONFIG}" ]]; then
  # shellcheck disable=SC1090
  source "${BASE_MODEL_CONFIG}"
fi

if [[ -f "${CONFIG_FILE}" ]]; then
  # shellcheck disable=SC1090
  source "${CONFIG_FILE}"
fi

ASCEND_ENV_SCRIPT="${ASCEND_ENV_SCRIPT:-/usr/local/Ascend/ascend-toolkit/set_env.sh}"
UV_PYTHON_VERSION="${UV_PYTHON_VERSION:-3.10.14}"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required but was not found in PATH." >&2
  exit 1
fi

if [[ -f "${ASCEND_ENV_SCRIPT}" ]]; then
  # shellcheck disable=SC1090
  set +u
  source "${ASCEND_ENV_SCRIPT}"
  set -u
else
  echo "Ascend environment script not found: ${ASCEND_ENV_SCRIPT}" >&2
  echo "Set ASCEND_ENV_SCRIPT to your local set_env.sh path." >&2
  exit 1
fi

echo "[1/4] Preparing uv Python ${UV_PYTHON_VERSION}"
uv python install "${UV_PYTHON_VERSION}"

echo "[2/4] Syncing base dependencies"
uv sync --python "${UV_PYTHON_VERSION}" --extra download --extra nlp --extra train --extra app --extra swift

echo "[3/4] Installing Ascend-specific runtime packages"
uv pip install "numpy<2" "torch==2.7.1" "torch-npu==2.7.1" decorator

if [[ "${INSTALL_DEEPSPEED:-0}" == "1" ]]; then
  echo "[3.1/4] Installing DeepSpeed"
  uv pip install deepspeed
fi

if [[ "${INSTALL_VLLM_ASCEND:-0}" == "1" ]]; then
  echo "[3.2/4] Installing vLLM Ascend runtime"
  uv pip install "vllm==0.11.0" "vllm-ascend==0.11.0rc3"
fi

echo "[4/4] Verifying NPU visibility"
uv run python train/verify_npu.py
