#!/bin/bash
# PMAID 推理启动脚本 - 支持 Blackwell GPU (GB10/RTX 50系列)

# 设置 CUDA 架构列表（欺骗 PyTorch 支持 sm_121）
export TORCH_CUDA_ARCH_LIST="8.0;8.6;8.9;9.0;12.0;12.0+PTX"

# 内存配置
export PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"

cd "$(dirname "$0")"
source ../venv/bin/activate

echo "============================================================"
echo "PMAID 推理启动"
echo "============================================================"
echo "CUDA 架构: $TORCH_CUDA_ARCH_LIST"
echo ""

python infer_demo.py
