#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

export CONFIG_FILE="${CONFIG_FILE:-${ROOT_DIR}/infer/config/qwen3_8b_pretrain_eval.env}"
export ADAPTER_PATH="${ADAPTER_PATH:-${ROOT_DIR}/model/adapters/qwen3_8b_pretrain}"
export DATASET_PATH="${DATASET_PATH:-${ROOT_DIR}/data/renjiTestLinchuangMianyi.jsonl.gz}"
export RESULT_PATH="${RESULT_PATH:-${ROOT_DIR}/infer/output/qwen3_8b_pretrain_renji_test_parallel_eval.json}"
export PREDICTIONS_PATH="${PREDICTIONS_PATH:-${ROOT_DIR}/infer/output/qwen3_8b_pretrain_renji_test_parallel_predictions.jsonl}"
export PROMPT_MODE="${PROMPT_MODE:-label_only}"
export EVAL_METHOD="${EVAL_METHOD:-choice_score}"
export EVAL_LABELS="${EVAL_LABELS:-无害,有害}"
export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES:-10,11,12,13,14,15}"

IFS=',' read -r -a DEVICES <<< "${ASCEND_RT_VISIBLE_DEVICES}"
NUM_SHARDS="${#DEVICES[@]}"
if [[ "${NUM_SHARDS}" -le 0 ]]; then
  echo "No devices provided in ASCEND_RT_VISIBLE_DEVICES" >&2
  exit 1
fi

RESULT_BASE="${RESULT_PATH%.json}"
PRED_BASE="${PREDICTIONS_PATH%.jsonl}"
LOG_DIR="${ROOT_DIR}/infer/output/parallel_logs"
mkdir -p "${LOG_DIR}"

declare -a PIDS=()
declare -a SHARD_PREDS=()

for shard_index in "${!DEVICES[@]}"; do
  device="${DEVICES[$shard_index]}"
  shard_result="${RESULT_BASE}.shard${shard_index}.json"
  shard_pred="${PRED_BASE}.shard${shard_index}.jsonl"
  shard_log="${LOG_DIR}/$(basename "${PRED_BASE}").shard${shard_index}.log"
  rm -f "${shard_result}" "${shard_pred}" "${shard_log}"
  SHARD_PREDS+=("${shard_pred}")

  (
    export ASCEND_RT_VISIBLE_DEVICES="${device}"
    export RESULT_PATH="${shard_result}"
    export PREDICTIONS_PATH="${shard_pred}"
    export SHARD_INDEX="${shard_index}"
    export NUM_SHARDS="${NUM_SHARDS}"
    export MODEL_LOAD_MODE="${MODEL_LOAD_MODE:-direct_device}"
    export PROGRESS_INTERVAL="${PROGRESS_INTERVAL:-1000}"
    bash "${ROOT_DIR}/infer/eval_qwen_text_910.sh"
  ) > "${shard_log}" 2>&1 &
  pid="$!"
  PIDS+=("${pid}")
  echo "started shard=${shard_index} device=${device} pid=${pid} log=${shard_log}"
done

failed=0
for pid in "${PIDS[@]}"; do
  if ! wait "${pid}"; then
    failed=1
  fi
done

if [[ "${failed}" -ne 0 ]]; then
  echo "At least one shard failed. Check ${LOG_DIR}" >&2
  exit 1
fi

uv run python scripts/merge_eval_predictions.py \
  --inputs "${SHARD_PREDS[@]}" \
  --output-predictions "${PREDICTIONS_PATH}" \
  --output-report "${RESULT_PATH}" \
  --model-path "${MODEL_PATH:-${ROOT_DIR}/model/Qwen3-8B}" \
  --adapter-path "${ADAPTER_PATH}" \
  --dataset-path "${DATASET_PATH}" \
  --prompt-mode "${PROMPT_MODE}" \
  --eval-method "${EVAL_METHOD}" \
  --eval-labels "${EVAL_LABELS}"

BENCHMARK_PATH="${RESULT_BASE}_benchmark.json"
uv run python scripts/benchmark_case_pathogen_metrics.py \
  --predictions "${PREDICTIONS_PATH}" \
  --output "${BENCHMARK_PATH}"

echo "merged_report=${RESULT_PATH}"
echo "merged_predictions=${PREDICTIONS_PATH}"
echo "benchmark=${BENCHMARK_PATH}"
