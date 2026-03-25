#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

export CONFIG_FILE="${CONFIG_FILE:-${ROOT_DIR}/infer/config/qwen3_8b_pretrain_eval.env}"
export MODEL_PATH="${MODEL_PATH:-${ROOT_DIR}/model/Qwen3-8B}"
export INPUT_TEST_PATH="${INPUT_TEST_PATH:-${ROOT_DIR}/data/renjiTestLinchuangMianyi.jsonl.gz}"
export DATASET_PATH="${DATASET_PATH:-${ROOT_DIR}/data/renjiTestLinchuangMianyi_nohint.jsonl.gz}"
export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES:-0,1,2,3,4,5,6,7}"
export PROMPT_MODE="${PROMPT_MODE:-label_only}"
export EVAL_METHOD="${EVAL_METHOD:-choice_score}"
export EVAL_LABELS="${EVAL_LABELS:-无害,有害}"
export HARMFUL_LABEL_BIAS="${HARMFUL_LABEL_BIAS:-0.0}"

if [[ "$#" -lt 1 ]]; then
  echo "Usage: $0 <checkpoint-path-or-name>" >&2
  exit 1
fi

checkpoint_arg="$1"
adapter_root="${ROOT_DIR}/model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card"
if [[ -d "${checkpoint_arg}" ]]; then
  checkpoint_path="${checkpoint_arg}"
elif [[ -d "${adapter_root}/${checkpoint_arg}" ]]; then
  checkpoint_path="${adapter_root}/${checkpoint_arg}"
else
  echo "Checkpoint not found: ${checkpoint_arg}" >&2
  exit 1
fi

if [[ ! -f "${INPUT_TEST_PATH}" ]]; then
  echo "Input test dataset not found: ${INPUT_TEST_PATH}" >&2
  exit 1
fi

if [[ ! -f "${DATASET_PATH}" ]]; then
  uv run python "${ROOT_DIR}/scripts/strip_initial_judgement_from_jsonl.py" \
    --input "${INPUT_TEST_PATH}" \
    --output "${DATASET_PATH}"
fi

checkpoint_name="$(basename "${checkpoint_path}")"
result_path="${ROOT_DIR}/infer/output/qwen3_8b_nohint_${checkpoint_name}_renji_test_choicescore_eval.json"
predictions_path="${ROOT_DIR}/infer/output/qwen3_8b_nohint_${checkpoint_name}_renji_test_choicescore_predictions.jsonl"

env \
  CONFIG_FILE="${CONFIG_FILE}" \
  MODEL_PATH="${MODEL_PATH}" \
  ADAPTER_PATH="${checkpoint_path}" \
  DATASET_PATH="${DATASET_PATH}" \
  RESULT_PATH="${result_path}" \
  PREDICTIONS_PATH="${predictions_path}" \
  ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES}" \
  PROMPT_MODE="${PROMPT_MODE}" \
  EVAL_METHOD="${EVAL_METHOD}" \
  EVAL_LABELS="${EVAL_LABELS}" \
  HARMFUL_LABEL_BIAS="${HARMFUL_LABEL_BIAS}" \
  bash "${ROOT_DIR}/infer/eval_qwen_text_parallel_910.sh"
