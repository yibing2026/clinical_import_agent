# GMU (广州医科大学) 病原体检测 SFT 微调

基于 Qwen3-8B 预训练模型，使用 GMU 医院的 mNGS 病原体检测数据进行 LoRA 微调。

## 目录结构

```
GMU/
├── data/
│   ├── origin/          # 原始数据（CSV 文件）
│   │   ├── sample.csv
│   │   ├── mngs_report.csv
│   │   ├── mngs_result.csv
│   │   ├── pathogen.csv
│   │   └── patient_mapping.csv
│   └── process/         # 处理后的 SFT 数据集
│       ├── gmu_pathogen_detection_sft.jsonl       # SFT 格式（messages）
│       └── gmu_pathogen_detection.jsonl           # 原始 JSONL 格式
├── model/               # 微调产出的模型 checkpoint
│   └── qwen3_8b_pretrain_gmu_sft/
├── train/               # 微调脚本和配置
│   ├── run.sh           # 启动微调
│   └── sft.env          # 微调参数配置
├── evaluate.py          # 评估脚本
└── README.md
```

## 数据集

### 来源
广州医科大学（GMU）提供的 mNGS（宏基因组二代测序）病原体检测数据。

### 统计信息
- **SFT 样本数**: 3,896 条
- **原始样本**: 5,306 条
- **唯一患者**: 4,607 人
- **病原体记录**: 1,021,218 条

### 数据格式
SFT 数据集 (`gmu_pathogen_detection_sft.jsonl`) 采用 OpenAI messages 格式：
- **system**: 角色设定（临床感染病学专家）
- **user**: 样本类型、临床信息、DNA/RNA 检测摘要、病原体详细数据
- **assistant**: 检测结果（检出的病原体及 reads 数）

## 微调配置

| 参数 | 值 |
|------|-----|
| 基座模型 | Qwen3-8B |
| 初始 adapter | `model/adapters/qwen3_8b_pretrain` |
| 训练方式 | LoRA |
| 目标模块 | q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj |
| 学习率 | 5e-5 |
| 批次大小 | 1 per device × 8 GPUs × 8 梯度累积 = 64 |
| 最大长度 | 2048 |
| Epochs | 3 |
| 精度 | float16 |
| 硬件 | 8 × Ascend 910 NPU |

## 使用方法

### 启动微调

```bash
cd /data/PMAID/zhaoym/project/PMAID/Hospitals/GMU
bash train/run.sh
```

### 自定义参数

通过环境变量覆盖默认配置：

```bash
# 调整学习率
LEARNING_RATE=2e-5 bash train/run.sh

# 调整 epoch 数
NUM_TRAIN_EPOCHS=5 bash train/run.sh

# 使用部分 GPU
ASCEND_RT_VISIBLE_DEVICES=0,1,2,3 NPROC_PER_NODE=4 bash train/run.sh

# 调整最大序列长度
MAX_LENGTH=4096 bash train/run.sh
```

### 评估

```bash
# 查看数据统计
python evaluate.py

# 评估预测结果
python evaluate.py predictions.jsonl
```

## 评估指标

- **Detection Accuracy**: 是否正确预测检出/未检出
- **Pathogen Name Exact Match**: 病原体名称精确匹配
- **Genus-level Match**: 属级别匹配
- **Precision, Recall, F1**: 病原体预测的综合指标
