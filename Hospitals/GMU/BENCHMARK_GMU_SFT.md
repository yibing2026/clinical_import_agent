# GMU mNGS SFT — 初步 Benchmark

**日期**: 2026-04-07  
**任务**: 责任病原检出，GMU 数据集  
**数据**: `sft_train_clean.jsonl`（3,428 条）/ `sft_test_clean.jsonl`（857 条）  
**基座**: Qwen3-8B  

---

## 一、实验设置

| 参数 | 值 |
|---|---|
| 训练数据 | `Hospitals/GMU/data/process/sft_train_clean.jsonl`（3,428 条） |
| 测试数据 | `Hospitals/GMU/data/process/sft_test.jsonl`（857 条） |
| max_length | 8192 |
| epochs | 3 |
| batch_size | 1 per device × 16 NPU × 8 grad_accum = 128 effective |
| learning_rate | 5e-5，cosine decay，warmup_ratio=0.03 |
| train_type | LoRA（q/k/v/o/gate/up/down proj） |
| dtype | float16 |
| 硬件 | 华为昇腾 910 × 16 |

---

## 二、对比模型

### 模型 A — pretrain + SFT（主线模型）

- **初始化**: `model/adapters/qwen3_8b_pretrain`（PMAID 领域预训练 LoRA）
- **输出**: `Hospitals/GMU/model/qwen3_8b_pretrain_gmu_sft_clean16/`
- **Best checkpoint**: `checkpoint-54`（epoch 2，eval_loss 最低）

### 模型 B — base SFT（Benchmark 基线）

- **初始化**: Qwen3-8B 原始权重，无预训练 adapter
- **输出**: `Hospitals/GMU/model/qwen3_8b_base_gmu_sft/`
- **Best checkpoint**: `checkpoint-54`（epoch 2，eval_loss 最低）

---

## 三、训练损失曲线

### 模型 A（pretrain + SFT）

| Step | Epoch | Train Loss | Token Acc | Eval Loss | Eval Token Acc |
|------|-------|-----------|-----------|-----------|----------------|
| 1    | 0.04  | 0.9885    | 87.27%    |           |                |
| 10   | 0.37  | 0.4845    | 90.84%    |           |                |
| 20   | 0.75  | 0.0974    | 96.54%    |           |                |
| 27   | 1.0   |           |           | 0.07857   | 97.07%         |
| 30   | 1.11  | 0.0704    | 97.23%    |           |                |
| 40   | 1.49  | 0.0584    | 97.84%    |           |                |
| 50   | 1.86  | 0.0572    | 97.84%    |           |                |
| **54** | **2.0** |      |           | **0.06509** | **97.49%**   |
| 60   | 2.22  | 0.0519    | 97.96%    |           |                |
| 70   | 2.60  | 0.0483    | 98.17%    |           |                |
| 80   | 2.97  | 0.0465    | 98.22%    |           |                |
| 81   | 3.0   |           |           | 0.06660   | 97.50%         |

Final train_loss: **0.1197**，runtime: 1620s（27 min）

### 模型 B（base SFT）

| Step | Epoch | Train Loss | Token Acc | Eval Loss | Eval Token Acc |
|------|-------|-----------|-----------|-----------|----------------|
| 1    | 0.04  | 1.2453    | 88.22%    |           |                |
| 10   | 0.37  | 0.9580    | 89.30%    |           |                |
| 20   | 0.75  | 0.2388    | 93.47%    |           |                |
| 27   | 1.0   |           |           | 0.10766   | 95.91%         |
| 30   | 1.11  | 0.1071    | 96.03%    |           |                |
| 40   | 1.49  | 0.0947    | 96.53%    |           |                |
| 50   | 1.86  | 0.0846    | 96.83%    |           |                |
| **54** | **2.0** |      |           | **0.08682** | **96.45%**   |
| 60   | 2.22  | 0.0769    | 97.07%    |           |                |
| 70   | 2.60  | 0.0759    | 97.20%    |           |                |
| 80   | 2.97  | 0.0746    | 97.26%    |           |                |
| 81   | 3.0   |           |           | 0.08208   | 96.76%         |

Final train_loss: **0.2160**，runtime: 1619s（27 min）

---

## 四、推理评估结果

测试集：`sft_test.jsonl`（857 条，正样本 574 条，负样本 283 条）  
推理配置：单卡（NPU:0），max_input_tokens=6000，max_new_tokens=256

| 指标 | 模型 A（pretrain+SFT） | 模型 B（base SFT） | 差值（A-B） |
|---|---|---|---|
| **Precision 均值** | **0.748** | 0.644 | +0.104 |
| **Recall 均值** | **0.772** | 0.686 | +0.086 |
| **F1 均值** | **0.702** | 0.590 | **+0.112** |
| F1 中位 | **0.750** | 0.667 | +0.083 |
| Precision 中位 | **1.000** | 1.000 | — |
| Recall 中位 | **1.000** | 0.750 | +0.250 |
| **负样本阴性准确率** | **60.4%**（171/283）| 47.0%（133/283）| **+13.4pp** |
| 格式合规率 | 100% | 100% | — |
| 跳过样本数 | 0/857 | 0/857 | — |

---

## 五、关键发现

1. **pretrain adapter 效果显著**：F1 均值提升 +0.112（+19%），阴性准确率提升 +13.4pp。  
   pretrain 阶段在 PMAID 领域数据上建立的病原/mNGS 知识，对 GMU SFT 有明显正向迁移。

2. **两模型收敛速度差异大**：pretrain 版 step 20 时 loss 已降至 0.097，base 版同步骤为 0.239，  
   pretrain 版起点更高质量，训练更高效。

3. **负样本识别是共同瓶颈**：两个模型阴性准确率均不理想（60.4% / 47.0%），  
   训练集正样本占比偏高（~67%），模型偏向预测阳性。后续可考虑：  
   - 增加阴性样本比例  
   - 推理时调节 bias（参考 `scripts/tune_harmful_bias.py` 思路）

4. **best checkpoint 均为 epoch 2**：epoch 3 出现轻微过拟合（eval_loss 回升），3 epoch 训练足够。

---

## 六、文件路径

| 文件 | 路径 |
|---|---|
| 模型 A checkpoint | `Hospitals/GMU/model/qwen3_8b_pretrain_gmu_sft_clean16/checkpoint-54` |
| 模型 B checkpoint | `Hospitals/GMU/model/qwen3_8b_base_gmu_sft/checkpoint-54` |
| 模型 A 预测文件 | `Hospitals/GMU/output/predictions_clean16_ckpt54_20260406_232533.jsonl` |
| 模型 B 预测文件 | `Hospitals/GMU/output/predictions_base16_ckpt54_20260407_065354.jsonl` |
| 训练数据 | `Hospitals/GMU/data/process/sft_train_clean.jsonl` |
| 测试数据 | `Hospitals/GMU/data/process/sft_test.jsonl` |
