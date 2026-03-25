#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

export CONFIG_FILE="${CONFIG_FILE:-${ROOT_DIR}/infer/config/qwen3_8b_pretrain_eval.env}"
export MODEL_PATH="${MODEL_PATH:-${ROOT_DIR}/model/Qwen3-8B}"
export ADAPTER_ROOT="${ADAPTER_ROOT:-${ROOT_DIR}/model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card}"
export DATASET_PATH="${DATASET_PATH:-${ROOT_DIR}/data/splits/renji_uuid_dev_balanced_500_nohint.jsonl}"
export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES:-0,1,2,3,4,5,6,7}"
export PROMPT_MODE="${PROMPT_MODE:-label_only}"
export EVAL_METHOD="${EVAL_METHOD:-choice_score}"
export EVAL_LABELS="${EVAL_LABELS:-无害,有害}"
export HARMFUL_LABEL_BIAS="${HARMFUL_LABEL_BIAS:-0.0}"

if [[ ! -d "${ADAPTER_ROOT}" ]]; then
  echo "Adapter root not found: ${ADAPTER_ROOT}" >&2
  exit 1
fi

if [[ ! -f "${DATASET_PATH}" ]]; then
  echo "Dataset not found: ${DATASET_PATH}" >&2
  exit 1
fi

declare -a CHECKPOINTS=()
if [[ "$#" -gt 0 ]]; then
  for checkpoint in "$@"; do
    if [[ -d "${checkpoint}" ]]; then
      CHECKPOINTS+=("${checkpoint}")
    elif [[ -d "${ADAPTER_ROOT}/${checkpoint}" ]]; then
      CHECKPOINTS+=("${ADAPTER_ROOT}/${checkpoint}")
    else
      echo "Checkpoint not found: ${checkpoint}" >&2
      exit 1
    fi
  done
else
  mapfile -t CHECKPOINTS < <(find "${ADAPTER_ROOT}" -maxdepth 1 -mindepth 1 -type d -name 'checkpoint-*' | sort -V)
fi

if [[ "${#CHECKPOINTS[@]}" -eq 0 ]]; then
  echo "No checkpoints found under ${ADAPTER_ROOT}" >&2
  exit 1
fi

for checkpoint_path in "${CHECKPOINTS[@]}"; do
  checkpoint_name="$(basename "${checkpoint_path}")"
  result_path="${ROOT_DIR}/infer/output/qwen3_8b_nohint_${checkpoint_name}_dev500_choicescore_eval.json"
  predictions_path="${ROOT_DIR}/infer/output/qwen3_8b_nohint_${checkpoint_name}_dev500_choicescore_predictions.jsonl"

  echo "==> evaluating ${checkpoint_name}"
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
done

uv run python - <<'PY'
from __future__ import annotations

import json
from pathlib import Path

root = Path("infer/output")
rows = []
for path in sorted(root.glob("qwen3_8b_nohint_checkpoint-*_dev500_choicescore_eval_benchmark.json")):
    data = json.loads(path.read_text(encoding="utf-8"))
    rows.append(
        {
            "checkpoint": path.name.split("_")[3],
            "accuracy_pathogen": data["accuracy_pathogen"],
            "harmful_recall_pathogen": data["harmful_recall_pathogen"],
            "harmless_recall_pathogen": data["harmless_recall_pathogen"],
            "harmful_all_recall_case_ratio": data["harmful_all_recall_case_ratio"],
        }
    )

for row in rows:
    print(json.dumps(row, ensure_ascii=False))
PY
