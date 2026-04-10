#!/usr/bin/env bash
# GMU v3 — 推理 + 评估（训练完成后运行）
# 用法: bash Hospitals/GMU/eval/run_v3_infer_eval.sh [CHECKPOINT_STEP]
#   CHECKPOINT_STEP 可选，不传则自动找最新 checkpoint

set -euo pipefail

PMAID_ROOT="/data/PMAID/zhaoym/project/PMAID"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

export MODEL_PATH="${PMAID_ROOT}/model/Qwen3.5-9B"
export MODEL_TYPE="qwen3_5"
export OUTPUT_DIR="${PMAID_ROOT}/Hospitals/GMU/model/qwen35_9b_pretrain_gmu_sft_v3"
export VAL_DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_test.jsonl"
export VAL_DATASET_PATH_GZ=""
export MIN_READS="2"

# checkpoint 选择
if [[ -n "${1:-}" ]]; then
  export ADAPTER_PATH="${OUTPUT_DIR}/checkpoint-${1}"
else
  # 自动找 step 最大的 checkpoint
  export ADAPTER_PATH="$(ls -d "${OUTPUT_DIR}"/checkpoint-* 2>/dev/null | \
    awk -F'-' '{print $NF, $0}' | sort -n | tail -1 | awk '{print $2}')"
fi

echo "ADAPTER_PATH=${ADAPTER_PATH}"

# ── 推理 ─────────────────────────────────────────────────────────────────────
bash "${ROOT_DIR}/eval/infer.sh"

# 找刚生成的预测文件（最新的）
PRED_FILE="$(ls -t "${ROOT_DIR}/output/predictions_"*.jsonl 2>/dev/null | head -1)"
echo "Predictions: ${PRED_FILE}"

# ── 评估 ─────────────────────────────────────────────────────────────────────
echo ""
echo "======== 评估结果 ========"
uv run --no-sync python "${PMAID_ROOT}/Hospitals/GMU/data/process/gmu_eval.py" \
  --mode eval --pred "${PRED_FILE}"
