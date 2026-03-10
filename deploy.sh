#!/bin/bash
# 部署脚本 - 感染病病原分析系统

set -e

echo "========== 开始部署 PMAID 项目 =========="

# 1. 创建虚拟环境
echo "[1/6] 创建 Python 虚拟环境..."
python3 -m venv venv
source venv/bin/activate

# 2. 升级 pip
echo "[2/6] 升级 pip..."
pip install --upgrade pip

# 3. 安装基础依赖
echo "[3/6] 安装基础依赖..."
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu130

# 4. 安装 transformers 和相关依赖
echo "[4/6] 安装 transformers 和其他依赖..."
pip install transformers accelerate sentencepiece protobuf jieba

# 5. 安装其他依赖
echo "[5/6] 安装其他依赖..."
pip install pymysql pandas tqdm openpyxl requests streamlit pillow

# 6. 创建模型目录
echo "[6/6] 创建模型目录..."
mkdir -p infer/model/Qwen3-8B
mkdir -p infer/checkpoint
mkdir -p infer/output

echo "========== 部署完成 =========="
echo ""
echo "使用方法:"
echo "1. 激活环境: source venv/bin/activate"
echo "2. 下载模型: cd infer && python download_model.py"
echo "3. 运行推理: python infer_hf.py"
echo ""
