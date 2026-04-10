#!/usr/bin/env bash
# GMU SFT v2: bfloat16, lora_rank=16, max_length=6144, lr=3e-5
# 与 v1 (run_clean16.sh) 相比的变化:
#   - torch_dtype: float16 → bfloat16
#   - lora_rank: 8 → 16
#   - max_length: 8192 → 6144 (与推理 max_input_tokens=6144 对齐)
#   - learning_rate: 5e-5 → 3e-5

set -euo pipefail

PMAID_ROOT="/data/PMAID/zhaoym/project/PMAID"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

# Dataset (same as v1)
export DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_train_clean.jsonl"
export VAL_DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_test_clean.jsonl"
export DATASET_PATH_GZ=""
export VAL_DATASET_PATH_GZ=""

# New output dir
export OUTPUT_DIR="${PMAID_ROOT}/Hospitals/GMU/model/qwen3_8b_pretrain_gmu_sft_v2"

# v2 hyperparameters
export TORCH_DTYPE="bfloat16"
export LORA_RANK="16"
export LORA_ALPHA="32"
export MAX_LENGTH="6144"
export LEARNING_RATE="3e-5"

# 16 NPUs
# 3428 / (16 * 1 * 8) = 26.8 steps/epoch → save every 27 steps
export ASCEND_RT_VISIBLE_DEVICES_ALL="0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15"
export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES_ALL}"
export NPROC_PER_NODE="16"
export MASTER_PORT="29524"
export SAVE_STEPS="27"
export SAVE_TOTAL_LIMIT="4"

exec "${ROOT_DIR}/train/run.sh"
