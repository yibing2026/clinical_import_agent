#!/usr/bin/env bash
set -euo pipefail

LOG_DIR="./log"
mkdir -p "${LOG_DIR}"
LOG_FILE="${LOG_DIR}/infer_epoch8_renji_$(date +%Y%m%d_%H%M%S).log"

echo "Starting swift infer..."
echo "Logging to: ${LOG_FILE}"

# 把后续所有 stdout/stderr 同时输出到屏幕并写入日志文件
exec > >(tee -a "${LOG_FILE}") 2>&1
export VLLM_WORKER_MULTIPROC_METHOD=spawn
export VLLM_TRACE_FUNCTION=0
export PYTHONFAULTHANDLER=1
export CUDA_VISIBLE_DEVICES=0
export RAY_memory_monitor_refresh_ms=0

swift infer \
  --model ./model/Qwen3-8B/qwen/Qwen3-8B/ \
  --ckpt_dir ./checkpoint-50202 \
  --result_path ./output/epoch8/infer_epoch8_renji.jsonl \
  --temperature 0 \
  --infer_backend vllm \
  --val_dataset ./renjiTest5.jsonl \
  --model_type qwen3 \
  --logprobs False \
  --vllm_tensor_parallel_size 1 \
  --vllm_gpu_memory_utilization 0.6 \
  --vllm_enforce_eager

echo "Inference completed!"
