#!/usr/bin/env bash
# GMU SFT v2 base — 续跑 epoch 4-5，从 checkpoint-162 恢复

set -euo pipefail

PMAID_ROOT="/data/PMAID/zhaoym/project/PMAID"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

export DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_train_clean.jsonl"
export VAL_DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_test_clean.jsonl"
export DATASET_PATH_GZ=""
export VAL_DATASET_PATH_GZ=""

export OUTPUT_DIR="${PMAID_ROOT}/Hospitals/GMU/model/qwen3_8b_base_gmu_sft_v2"

# 与 v2 相同的超参
export TORCH_DTYPE="bfloat16"
export LORA_RANK="16"
export LORA_ALPHA="32"
export MAX_LENGTH="6144"
export LEARNING_RATE="3e-5"

# 续跑：无 pretrain adapter
export NO_PRETRAIN=1
export RESUME_FROM_CHECKPOINT="${OUTPUT_DIR}/checkpoint-162"
export NUM_TRAIN_EPOCHS="5"

# NPU 8-15
export ASCEND_RT_VISIBLE_DEVICES_ALL="8,9,10,11,12,13,14,15"
export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES_ALL}"
export NPROC_PER_NODE="8"
export MASTER_PORT="29525"
export SAVE_STEPS="54"
export SAVE_TOTAL_LIMIT="6"

exec "${ROOT_DIR}/train/run.sh"
