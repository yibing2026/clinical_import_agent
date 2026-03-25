#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

export CONFIG_FILE="${CONFIG_FILE:-${ROOT_DIR}/train/config/qwen35_9b_renji_label.env}"
export ADAPTER_PATH="${ADAPTER_PATH:-${ROOT_DIR}/model/adapters/qwen35_9b_renji_label}"
export DATASET_PATH="${DATASET_PATH:-${ROOT_DIR}/data/splits/renji_uuid_dev_10.jsonl}"
export RESULT_PATH="${RESULT_PATH:-${ROOT_DIR}/infer/output/qwen35_renji_dev_eval.json}"
export PREDICTIONS_PATH="${PREDICTIONS_PATH:-${ROOT_DIR}/infer/output/qwen35_renji_dev_predictions.jsonl}"
export PROMPT_MODE="${PROMPT_MODE:-label_only}"
export EVAL_LABELS="${EVAL_LABELS:-无害,有害}"
export EVAL_METHOD="${EVAL_METHOD:-choice_score}"

exec bash "${ROOT_DIR}/infer/eval_qwen35_910.sh"
