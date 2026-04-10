#!/usr/bin/env bash
# GMU SFT 推理启动脚本
# 用法:
#   bash eval/infer.sh                          # 使用 sft.env 默认路径
#   CHECKPOINT=126 bash eval/infer.sh           # 指定 checkpoint step
#   ADAPTER_PATH=/path/to/ckpt bash eval/infer.sh  # 完整手动覆盖

set -euo pipefail

PMAID_ROOT="/data/PMAID/zhaoym/project/PMAID"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

source "${PMAID_ROOT}/train/common/env.sh"
source "${ROOT_DIR}/train/sft.env"

# ── Adapter 路径：优先取环境变量，否则取 OUTPUT_DIR 下最新 checkpoint ────────
if [[ -n "${ADAPTER_PATH:-}" ]]; then
  : # 已由外部指定
elif [[ -n "${CHECKPOINT:-}" ]]; then
  ADAPTER_PATH="${OUTPUT_DIR}/checkpoint-${CHECKPOINT}"
else
  # 找 OUTPUT_DIR 下 step 最大的 checkpoint
  ADAPTER_PATH="$(ls -d "${OUTPUT_DIR}"/checkpoint-* 2>/dev/null | \
    awk -F'-' '{print $NF, $0}' | sort -n | tail -1 | awk '{print $2}')"
fi

if [[ -z "${ADAPTER_PATH:-}" || ! -d "${ADAPTER_PATH}" ]]; then
  echo "No adapter found. Set ADAPTER_PATH or run training first." >&2
  echo "  Tried: ${ADAPTER_PATH:-<unset>}" >&2
  exit 1
fi

# ── 测试集：按需解压 ─────────────────────────────────────────────────────────
if [[ ! -f "${VAL_DATASET_PATH}" ]]; then
  if [[ -z "${VAL_DATASET_PATH_GZ:-}" || ! -f "${VAL_DATASET_PATH_GZ}" ]]; then
    echo "Test dataset not found: ${VAL_DATASET_PATH}" >&2
    exit 1
  fi
  echo "Decompressing test dataset ..."
  gzip -dc "${VAL_DATASET_PATH_GZ}" > "${VAL_DATASET_PATH}"
fi

# ── 输出路径 ─────────────────────────────────────────────────────────────────
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
CKPT_NAME="$(basename "${ADAPTER_PATH}")"
OUTPUT_PREDICTIONS="${PREDICTIONS_PATH:-${ROOT_DIR}/output/predictions_${CKPT_NAME}_${TIMESTAMP}.jsonl}"

# ── Ascend 运行时 ────────────────────────────────────────────────────────────
ASCEND_ENV_SCRIPT="${ASCEND_ENV_SCRIPT:-/usr/local/Ascend/ascend-toolkit/set_env.sh}"
load_ascend_runtime "${ASCEND_ENV_SCRIPT}"

export TOKENIZERS_PARALLELISM="${TOKENIZERS_PARALLELISM:-false}"
export UV_CACHE_DIR="${UV_CACHE_DIR:-/tmp/uv-cache}"

echo "========================================"
echo "GMU Inference - Qwen3-8B LoRA"
echo "========================================"
echo "MODEL_PATH=${MODEL_PATH}"
echo "ADAPTER_PATH=${ADAPTER_PATH}"
echo "TEST_FILE=${VAL_DATASET_PATH}"
echo "OUTPUT=${OUTPUT_PREDICTIONS}"
echo "MAX_NEW_TOKENS=${MAX_NEW_TOKENS:-256}"
echo "========================================"

mkdir -p "${ROOT_DIR}/output"

exec uv run --no-sync --extra swift python "${ROOT_DIR}/eval/infer.py" \
  --model        "${MODEL_PATH}" \
  --adapter      "${ADAPTER_PATH}" \
  --test_file    "${VAL_DATASET_PATH}" \
  --output       "${OUTPUT_PREDICTIONS}" \
  --max_new_tokens "${MAX_NEW_TOKENS:-256}" \
  --max_input_tokens "${MAX_INPUT_TOKENS:-6144}" \
  --min_reads "${MIN_READS:-0}"\
  ${PROMPT_SUFFIX:+--prompt_suffix "${PROMPT_SUFFIX}"}
