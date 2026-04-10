#!/usr/bin/env bash
# 使用最新 sft_train_clean.jsonl（3428条，2026-04-06 22:18）16 卡训练
# 输出目录: Hospitals/GMU/model/qwen3_8b_pretrain_gmu_sft_clean16

set -euo pipefail

PMAID_ROOT="/data/PMAID/zhaoym/project/PMAID"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

# Override data paths to new clean dataset (3428 / 857 samples)
export DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_train_clean.jsonl"
export VAL_DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_test_clean.jsonl"
# These are already uncompressed; clear gz paths so run.sh skip decompression
export DATASET_PATH_GZ=""
export VAL_DATASET_PATH_GZ=""

# New output dir – don't overwrite the existing model
export OUTPUT_DIR="${PMAID_ROOT}/Hospitals/GMU/model/qwen3_8b_pretrain_gmu_sft_clean16"

# Use all 16 NPUs
# 3428 samples / (16 NPU * 1 batch * 8 grad_accum) = 26.8 steps/epoch → save every ~27 steps
export ASCEND_RT_VISIBLE_DEVICES_ALL="0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15"
export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES_ALL}"
export NPROC_PER_NODE="16"
export MASTER_PORT="29521"

# Adjust save_steps for new epoch length with 16 cards
export SAVE_STEPS="27"
export SAVE_TOTAL_LIMIT="4"

exec "${ROOT_DIR}/train/run.sh"
