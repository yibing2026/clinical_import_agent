#!/usr/bin/env bash

set -euo pipefail

PMAID_ROOT="/data/PMAID/zhaoym/project/PMAID"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

source "${PMAID_ROOT}/train/common/env.sh"
source "${ROOT_DIR}/train/sft.env"

# Allow caller to force-clear INIT_ADAPTER_PATH (set NO_PRETRAIN=1)
if [[ "${NO_PRETRAIN:-0}" == "1" ]]; then
  INIT_ADAPTER_PATH=""
fi

# ── 模型与 adapter 路径检查 ──────────────────────────────────────────────────
if [[ -z "${MODEL_PATH}" || ! -d "${MODEL_PATH}" ]]; then
  echo "Model directory not found: ${MODEL_PATH}" >&2
  exit 1
fi

if [[ -n "${INIT_ADAPTER_PATH}" && ! -d "${INIT_ADAPTER_PATH}" ]]; then
  echo "Init adapter directory not found: ${INIT_ADAPTER_PATH}" >&2
  exit 1
fi

# ── 训练集：按需从 gz 解压 ──────────────────────────────────────────────────
if [[ ! -f "${DATASET_PATH}" ]]; then
  if [[ -z "${DATASET_PATH_GZ:-}" || ! -f "${DATASET_PATH_GZ}" ]]; then
    echo "Train dataset not found: ${DATASET_PATH}" >&2
    echo "  gz source also missing: ${DATASET_PATH_GZ:-<unset>}" >&2
    exit 1
  fi
  echo "Decompressing train dataset: ${DATASET_PATH_GZ} -> ${DATASET_PATH}"
  mkdir -p "$(dirname "${DATASET_PATH}")"
  gzip -dc "${DATASET_PATH_GZ}" > "${DATASET_PATH}"
fi

# ── 验证集：按需从 gz 解压 ──────────────────────────────────────────────────
if [[ ! -f "${VAL_DATASET_PATH}" ]]; then
  if [[ -z "${VAL_DATASET_PATH_GZ:-}" || ! -f "${VAL_DATASET_PATH_GZ}" ]]; then
    echo "Val dataset not found: ${VAL_DATASET_PATH}" >&2
    echo "  gz source also missing: ${VAL_DATASET_PATH_GZ:-<unset>}" >&2
    exit 1
  fi
  echo "Decompressing val dataset: ${VAL_DATASET_PATH_GZ} -> ${VAL_DATASET_PATH}"
  mkdir -p "$(dirname "${VAL_DATASET_PATH}")"
  gzip -dc "${VAL_DATASET_PATH_GZ}" > "${VAL_DATASET_PATH}"
fi

# ── Ascend 运行时 ────────────────────────────────────────────────────────────
ASCEND_ENV_SCRIPT="${ASCEND_ENV_SCRIPT:-/usr/local/Ascend/ascend-toolkit/set_env.sh}"
load_ascend_runtime "${ASCEND_ENV_SCRIPT}"

mkdir -p "${OUTPUT_DIR}"
mkdir -p "${UV_CACHE_DIR:-/tmp/uv-cache}"

export ASCEND_RT_VISIBLE_DEVICES="${ASCEND_RT_VISIBLE_DEVICES:-${ASCEND_RT_VISIBLE_DEVICES_ALL:-0}}"
export NPROC_PER_NODE="${NPROC_PER_NODE:-8}"
export NNODES="${NNODES:-1}"
export NODE_RANK="${NODE_RANK:-0}"
export MASTER_ADDR="${MASTER_ADDR:-127.0.0.1}"
export MASTER_PORT="${MASTER_PORT:-29518}"
export HCCL_CONNECT_TIMEOUT="${HCCL_CONNECT_TIMEOUT:-1800}"
export PYTORCH_NPU_ALLOC_CONF="${PYTORCH_NPU_ALLOC_CONF:-expandable_segments:True}"
export TOKENIZERS_PARALLELISM="${TOKENIZERS_PARALLELISM:-false}"
export UV_CACHE_DIR="${UV_CACHE_DIR:-/tmp/uv-cache}"

if [[ "${GRADIENT_CHECKPOINTING:-1}" == "1" ]]; then
  gradient_checkpointing_arg="true"
else
  gradient_checkpointing_arg="false"
fi

SWIFT_ARGS=(
  --model "${MODEL_PATH}"
  --model_type "${MODEL_TYPE}"
  --dataset "${DATASET_PATH}"
  --val_dataset "${VAL_DATASET_PATH}"
  --output_dir "${OUTPUT_DIR}"
  --train_type "${TRAIN_TYPE:-lora}"
  --lora_rank "${LORA_RANK:-8}"
  --lora_alpha "${LORA_ALPHA:-32}"
  --attn_impl "${ATTN_IMPL:-eager}"
  --torch_dtype "${TORCH_DTYPE:-float16}"
  --ddp_backend "${DDP_BACKEND:-hccl}"
  --max_length "${MAX_LENGTH:-2048}"
  --num_train_epochs "${NUM_TRAIN_EPOCHS:-3}"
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
  --save_steps "${SAVE_STEPS:-42}"
  --save_total_limit "${SAVE_TOTAL_LIMIT:-3}"
  --logging_steps "${LOGGING_STEPS:-10}"
  --seed "${SEED:-42}"
  --add_version "${ADD_VERSION:-false}"
  --report_to "${REPORT_TO:-none}"
  --use_logits_to_keep "${USE_LOGITS_TO_KEEP:-true}"
  --ddp_find_unused_parameters "${DDP_FIND_UNUSED_PARAMETERS:-false}"
)

if [[ -n "${INIT_ADAPTER_PATH}" ]]; then
  SWIFT_ARGS+=(--adapters "${INIT_ADAPTER_PATH}")
fi

if [[ -n "${TARGET_MODULES:-}" ]]; then
  # shellcheck disable=SC2206
  target_modules_array=(${TARGET_MODULES})
  SWIFT_ARGS+=(--target_modules "${target_modules_array[@]}")
fi


if [[ -n "${RESUME_FROM_CHECKPOINT:-}" ]]; then
  SWIFT_ARGS+=(--resume_from_checkpoint "${RESUME_FROM_CHECKPOINT}")
fi

echo "========================================"
echo "GMU SFT - Qwen3-8B Pretrain + LoRA"
echo "========================================"
echo "MODEL_PATH=${MODEL_PATH}"
echo "MODEL_TYPE=${MODEL_TYPE}"
echo "INIT_ADAPTER_PATH=${INIT_ADAPTER_PATH:-}"
echo "DATASET_PATH=${DATASET_PATH}"
echo "VAL_DATASET_PATH=${VAL_DATASET_PATH}"
echo "OUTPUT_DIR=${OUTPUT_DIR}"
echo "ASCEND_RT_VISIBLE_DEVICES=${ASCEND_RT_VISIBLE_DEVICES}"
echo "NPROC_PER_NODE=${NPROC_PER_NODE}"
echo "TORCH_DTYPE=${TORCH_DTYPE:-float16}"
echo "MAX_LENGTH=${MAX_LENGTH:-2048}"
echo "NUM_TRAIN_EPOCHS=${NUM_TRAIN_EPOCHS:-3}"
echo "LEARNING_RATE=${LEARNING_RATE:-5e-5}"
echo "SAVE_STEPS=${SAVE_STEPS:-42}"
echo "========================================"

SWIFT_ENTRY="${PMAID_ROOT}/train/common/swift_sft_entry.py"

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
