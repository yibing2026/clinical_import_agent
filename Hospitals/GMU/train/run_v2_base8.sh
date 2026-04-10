#!/usr/bin/env bash
# GMU SFT v2 — base SFT (无pretrain), 8卡 (NPU 8-15)
# v2 超参: bfloat16, lora_rank=16, max_length=6144, lr=3e-5

set -euo pipefail

PMAID_ROOT="/data/PMAID/zhaoym/project/PMAID"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

export DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_train_clean.jsonl"
export VAL_DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_test_clean.jsonl"
export DATASET_PATH_GZ=""
export VAL_DATASET_PATH_GZ=""

export OUTPUT_DIR="${PMAID_ROOT}/Hospitals/GMU/model/qwen3_8b_base_gmu_sft_v2"

# v2 hyperparameters (same as pretrain version for fair comparison)
export TORCH_DTYPE="bfloat16"
export LORA_RANK="16"
export LORA_ALPHA="32"
export MAX_LENGTH="6144"
export LEARNING_RATE="3e-5"

# NO pretrain adapter
export NO_PRETRAIN=1

# NPU 8-15
# 3428 / (8 * 1 * 8) = 53.6 steps/epoch → save every 54 steps
export ASCEND_RT_VISIBLE_DEVICES_ALL="8,9,10,11,12,13,14,15"
export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES_ALL}"
export NPROC_PER_NODE="8"
export MASTER_PORT="29525"
export SAVE_STEPS="54"
export SAVE_TOTAL_LIMIT="4"

exec "${ROOT_DIR}/train/run.sh"
