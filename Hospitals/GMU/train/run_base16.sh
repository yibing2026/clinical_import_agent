#!/usr/bin/env bash
# Benchmark: 无 pretrain adapter，从 Qwen3-8B base 直接 SFT，16 卡

set -euo pipefail

PMAID_ROOT="/data/PMAID/zhaoym/project/PMAID"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

export NO_PRETRAIN=1
export OUTPUT_DIR="${PMAID_ROOT}/Hospitals/GMU/model/qwen3_8b_base_gmu_sft"
export DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_train_clean.jsonl"
export VAL_DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_test_clean.jsonl"
export DATASET_PATH_GZ=""
export VAL_DATASET_PATH_GZ=""
export ASCEND_RT_VISIBLE_DEVICES_ALL="0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15"
export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES_ALL}"
export NPROC_PER_NODE="16"
export MASTER_PORT="29522"
export SAVE_STEPS="27"
export SAVE_TOTAL_LIMIT="4"

exec "${ROOT_DIR}/train/run.sh"
