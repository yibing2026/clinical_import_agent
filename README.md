# PMAID - 基于 LLM 的感染病病原分析系统

## 📋 项目简介

PMAID (Pathogen Analysis with AI Diagnosis) 是一个基于 **Qwen3-8B** 大语言模型的感染病病原分析系统。通过分析 mNGS (宏基因组测序) 数据，结合患者临床表型，判断检出病原是否导致患者的临床症状。

### 核心功能

- 🔬 **病原分析**: 分析细菌、真菌、寄生虫、病毒等四类病原的 mNGS 数据
- 🧬 **多维度判断**: 结合检出序列数、覆盖率、丰度、临床表型等多维度信息
- 🤖 **AI 推理**: 基于 Qwen3-8B 模型进行智能判断 (有害/无害/背景污染)
- 🌐 **Web 应用**: Streamlit 可视化界面，支持批量样本处理

## 🏗️ 项目架构

```
PMAID/
├── infer/                      # 推理模块
│   ├── download_model.py       # 模型下载脚本
│   ├── infer_hf.py             # Transformers 推理 (单条)
│   ├── infer_demo.py           # 演示推理脚本
│   ├── infer_simple.py         # 简化测试脚本
│   ├── infer.sh                # Swift VLLM 批量推理
│   ├── sample_input.jsonl      # 示例输入数据
│   ├── dataSetAll.py           # 训练数据生成
│   ├── testSet.py              # 测试数据生成
│   └── model/                  # 模型存放目录
│       └── Qwen3-8B/           # Qwen3-8B 基座模型
├── app/streamlit/              # Web 应用
│   └── io.py                   # Streamlit 主程序
├── venv/                       # Python 虚拟环境
├── deploy.sh                   # 自动部署脚本
└── DEPLOY.md                   # 详细部署文档
```

## 🚀 快速开始

### 1. 环境部署

```bash
# 方式一：自动部署
chmod +x deploy.sh
./deploy.sh

# 方式二：手动部署 (如果自动部署失败)
python3 -m venv venv
source venv/bin/activate

# 安装 PyTorch (CUDA 13.0+)
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu130

# 安装其他依赖
pip install transformers accelerate sentencepiece protobuf jieba
pip install pandas openpyxl requests tqdm
```

### 2. 下载模型

```bash
source venv/bin/activate
cd infer

# 方式一：从 ModelScope 下载 (推荐国内用户)
python download_model.py

# 方式二：从 HuggingFace 下载 (会自动缓存)
# 运行 infer_demo.py 时会自动下载
```

### 3. 运行推理

#### 方式一：演示推理 (推荐首次测试)

```bash
cd infer
source ../venv/bin/activate
python infer_demo.py
```

此脚本使用 `sample_input.jsonl` 中的示例数据进行单条推理测试。

#### 方式二：单条推理

```bash
cd infer
python infer_hf.py
```

修改脚本中的 `MODEL_DIR` 和 `INPUT_JSONL` 路径以使用自己的数据。

#### 方式三：批量推理 (使用 VLLM)

```bash
cd infer
./infer.sh
```

需要先安装 `ms-swift` 和 `vllm`，并配置好模型路径和检查点路径。

#### 方式四：Web 应用

```bash
cd app/streamlit
source ../../venv/bin/activate
streamlit run io.py --server.port 18091
```

访问 `http://localhost:18091` 使用 Web 界面。

## 📊 数据格式

### 输入数据 (JSONL)

```json
{
  "messages": [
    {"role": "system", "content": "请你扮演一个感染病分析师..."},
    {"role": "user", "content": "病原基本信息：..."},
    {"role": "assistant", "content": "自动化判断结果为：有害。"},
    {"role": "user", "content": "患者信息为：..."}
  ],
  "UUID": "样本ID",
  "Latin": "Staphylococcus_aureus",
  "Chinese": "金黄色葡萄球菌",
  "Flag": "有害",
  ...
}
```

### 关键字段说明

| 字段 | 说明 |
|------|------|
| `messages` | 对话历史，包含系统提示、病原信息、患者信息等 |
| `UUID` | 样本唯一标识 |
| `Latin` | 病原拉丁名 |
| `Chinese` | 病原中文名 |
| `Flag` | 自动化判断结果 (无害/有害/背景) |
| `检出序列数` | mNGS 检出该病原的序列数量 |
| `覆盖率` | 病原基因组被检测到的比例 |
| `丰度` | 该病原在同类病原中的相对丰度 |

## ⚙️ 配置说明

### 模型配置

编辑 `infer/infer_hf.py`:

```python
MODEL_DIR = "./model/Qwen3-8B"      # 模型路径
INPUT_JSONL = "./renjiTest5.jsonl"  # 输入数据路径
MAX_NEW_TOKENS = 512                 # 最大生成长度
```

### 数据库配置 (可选)

编辑 `infer/dataSetAll.py` 和 `app/streamlit/io.py`:

```python
db = pymysql.connect(
    host="10.49.55.8",
    port=8084,
    user="root",
    password="Hello,123",
    database="ganran",
)
```

## 📁 模型文件

模型通过 DVC 管理，文件信息：

| 文件 | 大小 | 说明 |
|------|------|------|
| `base_model.tgz` | ~26GB | Qwen3-8B 基座模型 |
| `lora_model.tgz` | ~232MB | LoRA 微调权重 |
| `renjiTrainLinchuangMianyi.jsonl.gz` | ~54MB | 训练数据集 |
| `renjiTestLinchuangMianyi.jsonl.gz` | ~40MB | 测试数据集 |

使用 DVC 拉取:
```bash
pip install dvc
dvc pull
```

## 🔧 系统要求

- **操作系统**: Linux (推荐 Ubuntu 20.04+)
- **Python**: 3.10+
- **CUDA**: 13.0+ (GPU 推理)
- **GPU**: 建议 40GB+ 显存 (Qwen3-8B)
- **内存**: 建议 16GB+
- **磁盘**: 至少 30GB 可用空间

## 📝 常见问题

### 1. CUDA 内存不足

减小 `max_new_tokens` 或使用量化加载:

```python
model = AutoModelForCausalLM.from_pretrained(
    MODEL_DIR,
    load_in_8bit=True,  # 8bit 量化
    # 或 load_in_4bit=True,  # 4bit 量化
    ...
)
```

### 2. 模型下载失败

- 使用 ModelScope 镜像 (国内更快)
- 手动下载后放到 `model/Qwen3-8B/` 目录
- 检查 HuggingFace 访问权限

### 3. MySQL 连接失败

- Web 应用在无数据库时会使用模拟数据继续运行
- 检查数据库配置和网络连接

### 4. Blackwell 架构 GPU (RTX 50系列/GB10) 无法使用 CUDA

如果遇到 `cuda capability 12.1` 警告且 GPU 无法启用，需要设置环境变量欺骗 PyTorch：

```bash
# 设置 CUDA 架构列表（包含 12.0，欺骗 PyTorch 支持 sm_121）
export TORCH_CUDA_ARCH_LIST="8.0;8.6;8.9;9.0;12.0;12.0+PTX"

# 内存配置（可选）
export PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"

# 然后运行推理
python infer_demo.py
```

或者创建启动脚本 `run.sh`：

```bash
#!/bin/bash
export TORCH_CUDA_ARCH_LIST="8.0;8.6;8.9;9.0;12.0;12.0+PTX"
export PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"

source ../venv/bin/activate
python infer_demo.py
```

**注意**：此方法适用于 PyTorch 暂不完全支持 sm_121 的情况（如 GB10/RTX 50系列），
PyTorch 会自动将代码降级到 sm_120 运行。

## 📚 相关技术

- [Qwen3](https://github.com/QwenLM/Qwen3) - 阿里云通义千问大模型
- [Transformers](https://huggingface.co/docs/transformers) - HuggingFace 模型库
- [Swift](https://github.com/modelscope/swift) - 模型微调框架
- [VLLM](https://github.com/vllm-project/vllm) - 高性能推理引擎
- [Streamlit](https://streamlit.io/) - Web 应用框架
