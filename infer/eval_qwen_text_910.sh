#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

ASCEND_CONFIG="${ROOT_DIR}/train/config/ascend_910.env"
CONFIG_FILE="${CONFIG_FILE:-${ROOT_DIR}/infer/config/qwen3_8b_pretrain_eval.env}"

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

export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES:-0}"
export MODEL_PATH="${MODEL_PATH:-${ROOT_DIR}/model/Qwen3-8B}"
export ADAPTER_PATH="${ADAPTER_PATH:-${ROOT_DIR}/model/adapters/qwen3_8b_pretrain}"
export DATASET_PATH="${DATASET_PATH:-${ROOT_DIR}/data/renjiTestLinchuangMianyi.jsonl.gz}"
export RESULT_PATH="${RESULT_PATH:-${ROOT_DIR}/infer/output/qwen3_8b_pretrain_renji_test_eval.json}"
export PREDICTIONS_PATH="${PREDICTIONS_PATH:-${ROOT_DIR}/infer/output/qwen3_8b_pretrain_renji_test_predictions.jsonl}"
export TORCH_DTYPE="${TORCH_DTYPE:-float16}"
export PROMPT_MODE="${PROMPT_MODE:-label_only}"
export EVAL_LABELS="${EVAL_LABELS:-无害,有害}"
export EVAL_METHOD="${EVAL_METHOD:-choice_score}"
export PROGRESS_INTERVAL="${PROGRESS_INTERVAL:-1000}"
export PYTORCH_NPU_ALLOC_CONF="${PYTORCH_NPU_ALLOC_CONF:-expandable_segments:True}"
export TOKENIZERS_PARALLELISM="${TOKENIZERS_PARALLELISM:-false}"
export TRANSFORMERS_NO_ADVISORY_WARNINGS=1
export PYTHONWARNINGS="${PYTHONWARNINGS:-ignore:.*owner does not match the current owner.*:UserWarning}"

exec uv run python infer/eval_qwen_text_910.py
