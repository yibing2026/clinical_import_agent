#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

ASCEND_CONFIG="${ROOT_DIR}/train/config/ascend_910.env"
CONFIG_FILE="${CONFIG_FILE:-${ROOT_DIR}/train/config/qwen3_8b_pretrain_renji_swift_14card.env}"

if [[ -f "${ASCEND_CONFIG}" ]]; then
  # shellcheck disable=SC1090
  source "${ASCEND_CONFIG}"
fi

if [[ -f "${CONFIG_FILE}" ]]; then
  # shellcheck disable=SC1090
  source "${CONFIG_FILE}"
fi

ASCEND_ENV_SCRIPT="${ASCEND_ENV_SCRIPT:-/usr/local/Ascend/ascend-toolkit/set_env.sh}"
MODEL_PATH="${MODEL_PATH:-${ROOT_DIR}/model/Qwen3-8B}"
MODEL_TYPE="${MODEL_TYPE:-qwen3}"
INIT_ADAPTER_PATH="${INIT_ADAPTER_PATH:-${ROOT_DIR}/model/adapters/qwen3_8b_pretrain}"
REFERENCE_DATASET_PATH_GZ="${REFERENCE_DATASET_PATH_GZ:-${ROOT_DIR}/data/renjiTrainLinchuangMianyi.jsonl.gz}"
DATASET_PATH="${DATASET_PATH:-${ROOT_DIR}/data/renjiTrainLinchuangMianyi.jsonl}"
OUTPUT_DIR="${OUTPUT_DIR:-${ROOT_DIR}/model/adapters/qwen3_8b_pretrain_renji_label_swift}"

if [[ ! -d "${MODEL_PATH}" ]]; then
  echo "Model directory not found: ${MODEL_PATH}" >&2
  exit 1
fi

if [[ ! -d "${INIT_ADAPTER_PATH}" ]]; then
  echo "Init adapter directory not found: ${INIT_ADAPTER_PATH}" >&2
  exit 1
fi

if [[ ! -f "${DATASET_PATH}" ]]; then
  if [[ ! -f "${REFERENCE_DATASET_PATH_GZ}" ]]; then
    echo "Dataset file not found: ${DATASET_PATH}" >&2
    echo "Reference gzip dataset not found: ${REFERENCE_DATASET_PATH_GZ}" >&2
    exit 1
  fi
  mkdir -p "$(dirname "${DATASET_PATH}")"
  echo "Preparing uncompressed dataset for swift: ${DATASET_PATH}"
  gzip -dc "${REFERENCE_DATASET_PATH_GZ}" > "${DATASET_PATH}"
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
mkdir -p "${UV_CACHE_DIR:-/tmp/uv-cache}"

export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES_ALL:-${ASCEND_RT_VISIBLE_DEVICES:-0,1,2,3,4,5,6,7,8,9,10,11,12,13}}"
export NPROC_PER_NODE="${NPROC_PER_NODE:-14}"
export NNODES="${NNODES:-1}"
export NODE_RANK="${NODE_RANK:-0}"
export MASTER_ADDR="${MASTER_ADDR:-127.0.0.1}"
export MASTER_PORT="${MASTER_PORT:-29518}"
export HCCL_CONNECT_TIMEOUT="${HCCL_CONNECT_TIMEOUT:-1800}"
export PYTORCH_NPU_ALLOC_CONF="${PYTORCH_NPU_ALLOC_CONF:-expandable_segments:True}"
export TOKENIZERS_PARALLELISM="${TOKENIZERS_PARALLELISM:-false}"
export UV_CACHE_DIR="${UV_CACHE_DIR:-/tmp/uv-cache}"

if [[ "${NPROC_PER_NODE}" -gt 1 ]]; then
  visible_device_count="$(awk -F',' '{print NF}' <<< "${ASCEND_RT_VISIBLE_DEVICES}")"
  if [[ "${visible_device_count}" -lt "${NPROC_PER_NODE}" ]]; then
    echo "ASCEND_RT_VISIBLE_DEVICES=${ASCEND_RT_VISIBLE_DEVICES}" >&2
    echo "NPROC_PER_NODE=${NPROC_PER_NODE}" >&2
    echo "Visible device count (${visible_device_count}) is smaller than NPROC_PER_NODE (${NPROC_PER_NODE})." >&2
    exit 1
  fi
fi

if [[ "${GRADIENT_CHECKPOINTING:-1}" == "1" ]]; then
  gradient_checkpointing_arg="true"
else
  gradient_checkpointing_arg="false"
fi

SWIFT_ARGS=(
  --model "${MODEL_PATH}"
  --model_type "${MODEL_TYPE}"
  --dataset "${DATASET_PATH}"
  --output_dir "${OUTPUT_DIR}"
  --train_type "${TRAIN_TYPE:-lora}"
  --adapters "${INIT_ADAPTER_PATH}"
  --attn_impl "${ATTN_IMPL:-eager}"
  --torch_dtype "${TORCH_DTYPE:-bfloat16}"
  --ddp_backend "${DDP_BACKEND:-hccl}"
  --max_length "${MAX_LENGTH:-1024}"
  --num_train_epochs "${NUM_TRAIN_EPOCHS:-1}"
  --max_steps "${MAX_STEPS:--1}"
  --per_device_train_batch_size "${PER_DEVICE_TRAIN_BATCH_SIZE:-1}"
  --gradient_accumulation_steps "${GRADIENT_ACCUMULATION_STEPS:-8}"
  --learning_rate "${LEARNING_RATE:-5e-5}"
  --weight_decay "${WEIGHT_DECAY:-0.0}"
  --warmup_ratio "${WARMUP_RATIO:-0.03}"
  --lr_scheduler_type "${LR_SCHEDULER_TYPE:-cosine}"
  --gradient_checkpointing "${gradient_checkpointing_arg}"
  --dataset_num_proc "${DATASET_NUM_PROC:-4}"
  --split_dataset_ratio 0
  --save_strategy steps
  --save_steps "${SAVE_STEPS:-200}"
  --save_total_limit "${SAVE_TOTAL_LIMIT:-3}"
  --logging_steps "${LOGGING_STEPS:-10}"
  --seed "${SEED:-42}"
  --add_version "${ADD_VERSION:-false}"
  --report_to "${REPORT_TO:-none}"
)

if [[ -n "${RESUME_FROM_CHECKPOINT:-}" ]]; then
  SWIFT_ARGS+=(--resume_from_checkpoint "${RESUME_FROM_CHECKPOINT}")
fi

if [[ -n "${TARGET_MODULES:-}" ]]; then
  # shellcheck disable=SC2206
  target_modules_array=(${TARGET_MODULES})
  SWIFT_ARGS+=(--target_modules "${target_modules_array[@]}")
fi

echo "========================================"
echo "Qwen3-8B pretrain renjiTrain SFT with swift"
echo "========================================"
echo "MODEL_PATH=${MODEL_PATH}"
echo "INIT_ADAPTER_PATH=${INIT_ADAPTER_PATH}"
echo "DATASET_PATH=${DATASET_PATH}"
echo "OUTPUT_DIR=${OUTPUT_DIR}"
echo "ASCEND_RT_VISIBLE_DEVICES=${ASCEND_RT_VISIBLE_DEVICES}"
echo "NPROC_PER_NODE=${NPROC_PER_NODE}"
echo "TORCH_DTYPE=${TORCH_DTYPE:-bfloat16}"
echo "MAX_LENGTH=${MAX_LENGTH:-1024}"
echo "MAX_STEPS=${MAX_STEPS:--1}"

SWIFT_ENTRY="${ROOT_DIR}/train/swift_sft_entry.py"

if [[ "${NPROC_PER_NODE}" -gt 1 ]]; then
  exec uv run --no-sync --extra swift python -m torch.distributed.run \
    --nproc_per_node "${NPROC_PER_NODE}" \
    --nnodes "${NNODES}" \
    --node_rank "${NODE_RANK}" \
    --master_addr "${MASTER_ADDR}" \
    --master_port "${MASTER_PORT}" \
    "${SWIFT_ENTRY}" "${SWIFT_ARGS[@]}"
fi

exec uv run --no-sync --extra swift python "${SWIFT_ENTRY}" "${SWIFT_ARGS[@]}"
