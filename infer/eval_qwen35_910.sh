#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

ASCEND_CONFIG="${ROOT_DIR}/train/config/ascend_910.env"
CONFIG_FILE="${CONFIG_FILE:-${ROOT_DIR}/train/config/qwen35_9b_renji_label.env}"
REQUESTED_ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES:-}"

if [[ -f "${ASCEND_CONFIG}" ]]; then
  # shellcheck disable=SC1090
  source "${ASCEND_CONFIG}"
fi

if [[ -f "${CONFIG_FILE}" ]]; then
  # shellcheck disable=SC1090
  source "${CONFIG_FILE}"
fi

ASCEND_ENV_SCRIPT="${ASCEND_ENV_SCRIPT:-/usr/local/Ascend/ascend-toolkit/set_env.sh}"

if [[ -f "${ASCEND_ENV_SCRIPT}" ]]; then
  # shellcheck disable=SC1090
  set +u
  source "${ASCEND_ENV_SCRIPT}"
  set -u
else
  echo "Ascend environment script not found: ${ASCEND_ENV_SCRIPT}" >&2
  exit 1
fi

if [[ -n "${REQUESTED_ASCEND_RT_VISIBLE_DEVICES}" ]]; then
  export ASCEND_RT_VISIBLE_DEVICES="${REQUESTED_ASCEND_RT_VISIBLE_DEVICES}"
else
  export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES:-0}"
fi
export MODEL_PATH="${MODEL_PATH:-${ROOT_DIR}/model/Qwen3.5-9B}"
export DATASET_PATH="${DATASET_PATH:-${ROOT_DIR}/data/renjiTestLinchuangMianyi.jsonl.gz}"
export RESULT_PATH="${RESULT_PATH:-${ROOT_DIR}/infer/output/qwen35_eval_report.json}"
export PREDICTIONS_PATH="${PREDICTIONS_PATH:-${ROOT_DIR}/infer/output/qwen35_eval_predictions.jsonl}"
export TORCH_DTYPE="${TORCH_DTYPE:-float16}"
export PROMPT_MODE="${PROMPT_MODE:-label_only}"
export MAX_NEW_TOKENS="${MAX_NEW_TOKENS:-256}"
export PROGRESS_INTERVAL="${PROGRESS_INTERVAL:-1000}"
export PYTORCH_NPU_ALLOC_CONF="${PYTORCH_NPU_ALLOC_CONF:-expandable_segments:True}"
export TOKENIZERS_PARALLELISM="${TOKENIZERS_PARALLELISM:-false}"
export TRANSFORMERS_NO_ADVISORY_WARNINGS=1
export PYTHONWARNINGS="${PYTHONWARNINGS:-ignore:.*owner does not match the current owner.*:UserWarning}"
export PYTHON_BIN="${PYTHON_BIN:-${ROOT_DIR}/.venv/bin/python}"
export TRANSFORMERS_OVERLAY_PATH="${TRANSFORMERS_OVERLAY_PATH:-}"
export PYTHONPATH_PREPEND="${PYTHONPATH_PREPEND:-}"

if [[ -n "${TRANSFORMERS_OVERLAY_PATH}" ]]; then
  if [[ -n "${PYTHONPATH:-}" ]]; then
    export PYTHONPATH="${TRANSFORMERS_OVERLAY_PATH}:${PYTHONPATH}"
  else
    export PYTHONPATH="${TRANSFORMERS_OVERLAY_PATH}"
  fi
fi

if [[ -n "${PYTHONPATH_PREPEND}" ]]; then
  if [[ -n "${PYTHONPATH:-}" ]]; then
    export PYTHONPATH="${PYTHONPATH_PREPEND}:${PYTHONPATH}"
  else
    export PYTHONPATH="${PYTHONPATH_PREPEND}"
  fi
fi

exec "${PYTHON_BIN}" infer/eval_qwen35_910.py
