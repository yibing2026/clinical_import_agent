#!/usr/bin/env bash
# GMU SFT v3 — Qwen3.5-9B pretrain+SFT, 8卡 (NPU 0-7)
# v3 超参: bfloat16, lora_rank=16, max_length=6144, lr=3e-5, 5 epochs

set -euo pipefail

PMAID_ROOT="/data/PMAID/zhaoym/project/PMAID"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

export BASE_MODEL_NAME="Qwen3.5-9B"
export MODEL_PATH="${PMAID_ROOT}/model/Qwen3.5-9B"
export MODEL_TYPE="qwen3_5"
export INIT_ADAPTER_PATH="${PMAID_ROOT}/model/adapters/qwen35_9b_pretrain/checkpoint-10000"

export DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_train_clean.jsonl"
export VAL_DATASET_PATH="${PMAID_ROOT}/Hospitals/GMU/data/process/sft_test_clean.jsonl"
export DATASET_PATH_GZ=""
export VAL_DATASET_PATH_GZ=""

export OUTPUT_DIR="${PMAID_ROOT}/Hospitals/GMU/model/qwen35_9b_pretrain_gmu_sft_v3"

# v3 hyperparameters (对齐 v2)
export TORCH_DTYPE="bfloat16"
export LORA_RANK="16"
export LORA_ALPHA="32"
export MAX_LENGTH="6144"
export LEARNING_RATE="3e-5"
export NUM_TRAIN_EPOCHS="5"

# NPU 0-7
# 3428 / (8 * 1 * 8) = 53.5 steps/epoch → 每 epoch 存一次
export ASCEND_RT_VISIBLE_DEVICES_ALL="0,1,2,3,4,5,6,7"
export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES_ALL}"
export NPROC_PER_NODE="8"
export MASTER_PORT="29530"
export SAVE_STEPS="54"
export SAVE_TOTAL_LIMIT="6"

exec "${ROOT_DIR}/train/run.sh"
