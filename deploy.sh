#!/usr/bin/env bash
# PMAID deployment script backed by uv

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "========== 开始部署 PMAID 项目 =========="
"${ROOT_DIR}/scripts/bootstrap_uv.sh"

echo "========== 部署完成 =========="
echo ""
echo "使用方法:"
echo "1. 同步环境: uv sync --extra download --extra nlp --extra app --extra swift"
echo "2. 下载模型: ./scripts/install_qwen35_9b.sh"
echo "3. 昇腾910评测: ./infer/eval_qwen35_910.sh"
echo ""
