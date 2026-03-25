#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

BASE_MODEL_CONFIG="${ROOT_DIR}/train/config/base_model.env"
ASCEND_CONFIG="${ROOT_DIR}/train/config/ascend_910.env"
CONFIG_FILE="${CONFIG_FILE:-${ROOT_DIR}/train/config/qwen35_9b_renji_label.env}"

if [[ -f "${BASE_MODEL_CONFIG}" ]]; then
  # shellcheck disable=SC1090
  source "${BASE_MODEL_CONFIG}"
fi

if [[ -f "${ASCEND_CONFIG}" ]]; then
  # shellcheck disable=SC1090
  source "${ASCEND_CONFIG}"
fi

if [[ -f "${CONFIG_FILE}" ]]; then
  # shellcheck disable=SC1090
  source "${CONFIG_FILE}"
fi

ASCEND_ENV_SCRIPT="${ASCEND_ENV_SCRIPT:-/usr/local/Ascend/ascend-toolkit/set_env.sh}"
MODEL_PATH="${MODEL_PATH:-${ROOT_DIR}/model/Qwen3.5-9B}"
OUTPUT_DIR="${OUTPUT_DIR:-${ROOT_DIR}/model/adapters/qwen35_9b_renji_label}"
DATASET_PATH="${DATASET_PATH:-${ROOT_DIR}/data/sft/train.jsonl}"
PYTHON_BIN="${PYTHON_BIN:-}"

if [[ ! -f "${DATASET_PATH}" ]]; then
  echo "Dataset file not found: ${DATASET_PATH}" >&2
  exit 1
fi

if [[ ! -d "${MODEL_PATH}" ]]; then
  echo "Model directory not found: ${MODEL_PATH}" >&2
  exit 1
fi

if [[ -f "${ASCEND_ENV_SCRIPT}" ]]; then
  # shellcheck disable=SC1090
  set +u
  source "${ASCEND_ENV_SCRIPT}"
  set -u
else
  echo "Ascend environment script not found: ${ASCEND_ENV_SCRIPT}" >&2
  exit 1
fi

mkdir -p "${OUTPUT_DIR}"

export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES:-0}"
export NPROC_PER_NODE="${NPROC_PER_NODE:-1}"
export NNODES="${NNODES:-1}"
export NODE_RANK="${NODE_RANK:-0}"
export MASTER_ADDR="${MASTER_ADDR:-127.0.0.1}"
export MASTER_PORT="${MASTER_PORT:-29500}"
export HCCL_CONNECT_TIMEOUT="${HCCL_CONNECT_TIMEOUT:-1800}"
export PYTORCH_NPU_ALLOC_CONF="${PYTORCH_NPU_ALLOC_CONF:-expandable_segments:True}"
export TOKENIZERS_PARALLELISM="${TOKENIZERS_PARALLELISM:-false}"
export TRANSFORMERS_NO_ADVISORY_WARNINGS=1
export CLEAN_LOGS="${CLEAN_LOGS:-1}"
export PYTHONWARNINGS="${PYTHONWARNINGS:-ignore:.*owner does not match the current owner.*:UserWarning,ignore:.*torch\\.distributed\\.run.*:RuntimeWarning}"
export PEFT_FALLBACK_SITE_PACKAGES="${PEFT_FALLBACK_SITE_PACKAGES:-}"
export TRANSFORMERS_OVERLAY_PATH="${TRANSFORMERS_OVERLAY_PATH:-}"
export PYTHONPATH_PREPEND="${PYTHONPATH_PREPEND:-}"

if [[ -n "${PYTHON_BIN}" ]]; then
  PYTHON_CMD=("${PYTHON_BIN}")
else
  PYTHON_CMD=(uv run python)
fi

if [[ "${NPROC_PER_NODE}" -gt 1 ]]; then
  visible_device_count="$(awk -F',' '{print NF}' <<< "${ASCEND_RT_VISIBLE_DEVICES}")"
  if [[ "${visible_device_count}" -lt "${NPROC_PER_NODE}" ]]; then
    echo "ASCEND_RT_VISIBLE_DEVICES=${ASCEND_RT_VISIBLE_DEVICES}" >&2
    echo "NPROC_PER_NODE=${NPROC_PER_NODE}" >&2
    echo "Visible device count (${visible_device_count}) is smaller than NPROC_PER_NODE (${NPROC_PER_NODE})." >&2
    echo "Set ASCEND_RT_VISIBLE_DEVICES_ALL or ASCEND_RT_VISIBLE_DEVICES to a comma-separated device list that matches NPROC_PER_NODE." >&2
    exit 1
  fi
fi

COMMON_ARGS=(
  train/train_qwen35_9b_npu.py
  --model-path "${MODEL_PATH}"
  --dataset-path "${DATASET_PATH}"
  --output-dir "${OUTPUT_DIR}"
  --max-length "${MAX_LENGTH:-1024}"
  --num-train-epochs "${NUM_TRAIN_EPOCHS:-3}"
  --max-steps "${MAX_STEPS:--1}"
  --per-device-train-batch-size "${PER_DEVICE_TRAIN_BATCH_SIZE:-1}"
  --gradient-accumulation-steps "${GRADIENT_ACCUMULATION_STEPS:-8}"
  --learning-rate "${LEARNING_RATE:-2e-4}"
  --weight-decay "${WEIGHT_DECAY:-0.0}"
  --warmup-ratio "${WARMUP_RATIO:-0.03}"
  --lr-scheduler-type "${LR_SCHEDULER_TYPE:-cosine}"
  --torch-dtype "${TORCH_DTYPE:-float16}"
  --attn-implementation "${ATTN_IMPLEMENTATION:-eager}"
  --supervision-mode "${SUPERVISION_MODE:-label_only}"
  --dataloader-num-workers "${DATALOADER_NUM_WORKERS:-0}"
  --save-steps "${SAVE_STEPS:-100}"
  --save-total-limit "${SAVE_TOTAL_LIMIT:-2}"
  --logging-steps "${LOGGING_STEPS:-5}"
  --seed "${SEED:-42}"
  --max-samples "${MAX_SAMPLES:-0}"
  --lora-rank "${LORA_RANK:-8}"
  --lora-alpha "${LORA_ALPHA:-16}"
  --lora-dropout "${LORA_DROPOUT:-0.05}"
  --lora-target-modules "${LORA_TARGET_MODULES:-q_proj,k_proj,v_proj,o_proj,in_proj_qkv,in_proj_a,in_proj_b,in_proj_z,out_proj,gate_proj,up_proj,down_proj}"
)

if [[ "${GRADIENT_CHECKPOINTING:-1}" == "1" ]]; then
  COMMON_ARGS+=(--gradient-checkpointing)
else
  COMMON_ARGS+=(--no-gradient-checkpointing)
fi

if [[ -n "${RESUME_FROM_CHECKPOINT:-}" ]]; then
  COMMON_ARGS+=(--resume-from-checkpoint "${RESUME_FROM_CHECKPOINT}")
fi

echo "========================================"
echo "Qwen3.5-9B renjiTrain SFT on Ascend 910"
echo "========================================"
echo "MODEL_PATH=${MODEL_PATH}"
echo "DATASET_PATH=${DATASET_PATH}"
echo "OUTPUT_DIR=${OUTPUT_DIR}"
echo "ASCEND_RT_VISIBLE_DEVICES=${ASCEND_RT_VISIBLE_DEVICES}"
echo "NPROC_PER_NODE=${NPROC_PER_NODE}"
echo "PYTHON_BIN=${PYTHON_BIN:-uv run python}"
echo "TRANSFORMERS_OVERLAY_PATH=${TRANSFORMERS_OVERLAY_PATH:-}"
echo "SUPERVISION_MODE=${SUPERVISION_MODE:-label_only}"
echo "TORCH_DTYPE=${TORCH_DTYPE:-float16}"
echo "MAX_LENGTH=${MAX_LENGTH:-1024}"
echo "MAX_STEPS=${MAX_STEPS:--1}"

if [[ "${NPROC_PER_NODE}" -gt 1 ]]; then
  if [[ "${CLEAN_LOGS}" == "1" ]]; then
    "${PYTHON_CMD[@]}" -m torch.distributed.run \
      --nproc_per_node "${NPROC_PER_NODE}" \
      --nnodes "${NNODES}" \
      --node_rank "${NODE_RANK}" \
      --master_addr "${MASTER_ADDR}" \
      --master_port "${MASTER_PORT}" \
      "${COMMON_ARGS[@]}" 2>&1 | python3 train/filter_training_logs.py
    exit "${PIPESTATUS[0]}"
  fi
  exec "${PYTHON_CMD[@]}" -m torch.distributed.run \
    --nproc_per_node "${NPROC_PER_NODE}" \
    --nnodes "${NNODES}" \
    --node_rank "${NODE_RANK}" \
    --master_addr "${MASTER_ADDR}" \
    --master_port "${MASTER_PORT}" \
    "${COMMON_ARGS[@]}"
fi

if [[ "${CLEAN_LOGS}" == "1" ]]; then
  "${PYTHON_CMD[@]}" "${COMMON_ARGS[@]}" 2>&1 | python3 train/filter_training_logs.py
  exit "${PIPESTATUS[0]}"
fi

exec "${PYTHON_CMD[@]}" "${COMMON_ARGS[@]}"
