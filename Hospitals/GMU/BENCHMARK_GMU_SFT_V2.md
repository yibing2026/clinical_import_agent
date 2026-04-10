# GMU mNGS SFT — Benchmark v2

**日期**: 2026-04-07  
**任务**: 责任病原检出，GMU 数据集  
**数据**: `sft_train_clean.jsonl`（3,428 条）/ `sft_test.jsonl`（857 条）  
**基座**: Qwen3-8B  

---

## 一、实验概览

| 版本 | 特征 | 卡数 | dtype | LoRA rank | max_length | lr | epochs |
|---|---|---|---|---|---|---|---|
| **v1** | 16卡，无 bias 过滤 | 16 | float16 | 8 | 8192 | 5e-5 | 3 |
| **v2** | 8卡×2组，min_reads=2 bias | 8 | bfloat16 | 16 | 6144 | 3e-5 | 5 |

> **注意**：v1 推理未启用 reads 阈值过滤（min_reads=0）；v2 推理默认 `MIN_READS=2`，会过滤掉 reads<2 的预测病原。两者指标差异同时包含模型质量和后处理改进两部分贡献。

---

## 二、评测结果汇总

测试集：857 条（正样本 574，负样本 283）

| 模型 | checkpoint | F1 均值 | Recall 均值 | Precision 均值 | 负样本准确率 | min_reads |
|---|---|---|---|---|---|---|
| v1 pretrain+SFT | ckpt-54 (ep2) | 0.702 | 0.772 | 0.748 | 60.4% (171/283) | 0 |
| v1 base SFT | ckpt-54 (ep2) | 0.590 | 0.686 | 0.644 | 47.0% (133/283) | 0 |
| **v2 pretrain+SFT** | ckpt-108 (ep2) | **0.758** | 0.811 | 0.797 | 67.8% (192/283) | 2 |
| v2 base SFT | ckpt-162 (ep3) | 0.659 | 0.700 | 0.772 | 73.5% (208/283) | 2 |
| **v2 pretrain+SFT** | ckpt-270 (ep5) | **0.759** | 0.799 | **0.835** | **74.6%** (211/283) | 2 |
| v2 base SFT | ckpt-270 (ep5) | 0.678 | 0.720 | 0.783 | 71.4% (202/283) | 2 |

---

## 三、训练损失（v2，5 epochs）

### 模型 A — pretrain+SFT v2

| Step | Epoch | Train Loss | Token Acc | Eval Loss | Eval Token Acc |
|------|-------|-----------|-----------|-----------|----------------|
| 1    | 0.02  | 0.9795    | 86.44%    |           |                |
| 10   | 0.19  | 0.4998    | 90.95%    |           |                |
| 20   | 0.37  | 0.1202    | 95.55%    |           |                |
| 54   | 1.00  |           |           | 0.07246   | 97.18%         |
| 80   | 1.49  | 0.0504    | 98.13%    |           |                |
| 108  | 2.00  |           |           | **0.06231** | 97.59%       |
| 150  | 2.79  | 0.0396    | 98.51%    |           |                |
| 162  | 3.00  |           |           | 0.06292   | 97.67%         |
| 216  | 4.00  |           |           | 0.06296   | 97.68%         |
| 240  | 4.45  | 0.0353    | 98.62%    |           |                |
| 270  | 5.00  | 0.0361    | 98.59%    | **0.06207** | 97.74%       |

### 模型 B — base SFT v2

| Step | Epoch | Train Loss | Token Acc | Eval Loss | Eval Token Acc |
|------|-------|-----------|-----------|-----------|----------------|
| 1    | 0.02  | 1.1933    | 88.19%    |           |                |
| 10   | 0.19  | 0.9949    | 89.07%    |           |                |
| 20   | 0.37  | 0.4049    | 91.97%    |           |                |
| 54   | 1.00  |           |           | 0.09745   | 96.04%         |
| 80   | 1.49  | 0.0794    | 97.06%    |           |                |
| 108  | 2.00  |           |           | 0.07892   | 96.85%         |
| 150  | 2.79  | 0.0655    | 97.69%    |           |                |
| 162  | 3.00  |           |           | 0.07728   | 96.95%         |
| 216  | 4.00  |           |           | 0.07423   | 97.04%         |
| 240  | 4.45  | 0.0630    | 97.56%    |           |                |
| 270  | 5.00  | 0.0608    | 97.75%    | **0.07331** | 97.09%       |

---

## 四、文件路径

### 模型 checkpoints（远程服务器 zhaoym@10.8.0.15）

| 模型 | 路径 |
|---|---|
| v1 pretrain+SFT | `Hospitals/GMU/model/qwen3_8b_pretrain_gmu_sft_clean16/checkpoint-54` |
| v1 base SFT | `Hospitals/GMU/model/qwen3_8b_base_gmu_sft/checkpoint-54` |
| v2 pretrain+SFT (best) | `Hospitals/GMU/model/qwen3_8b_pretrain_gmu_sft_v2/checkpoint-270` |
| v2 base SFT (best) | `Hospitals/GMU/model/qwen3_8b_base_gmu_sft_v2/checkpoint-270` |

所有路径均相对于 `/data/PMAID/zhaoym/project/PMAID/`。

### 预测文件

| 模型 | 预测文件 |
|---|---|
| v1 pretrain ckpt54 | `Hospitals/GMU/output/predictions_clean16_ckpt54_20260406_232533.jsonl` |
| v1 base ckpt54 | `Hospitals/GMU/output/predictions_base16_ckpt54_20260407_065354.jsonl` |
| v2 pretrain ckpt108 | `Hospitals/GMU/output/predictions_v2_pretrain_ckpt108_20260407_091515.jsonl` |
| v2 base ckpt162 | `Hospitals/GMU/output/predictions_v2_base_ckpt162_20260407_091515.jsonl` |
| v2 pretrain ckpt270 | `Hospitals/GMU/output/predictions_v2_pretrain_ckpt270_20260407_112131.jsonl` |
| v2 base ckpt270 | `Hospitals/GMU/output/predictions_v2_base_ckpt270_20260407_112131.jsonl` |

### 数据

| 用途 | 路径 |
|---|---|
| 训练集 | `Hospitals/GMU/data/process/sft_train_clean.jsonl`（3,428 条） |
| 测试集 | `Hospitals/GMU/data/process/sft_test.jsonl`（857 条） |
| 评测脚本 | `Hospitals/GMU/data/process/gmu_eval.py` |

### 训练脚本

| 脚本 | 用途 |
|---|---|
| `Hospitals/GMU/train/run_clean16.sh` | v1 pretrain+SFT，16 卡 |
| `Hospitals/GMU/train/run_base16.sh` | v1 base SFT，16 卡 |
| `Hospitals/GMU/train/run_v2_pretrain8.sh` | v2 pretrain+SFT，NPU 0-7 |
| `Hospitals/GMU/train/run_v2_base8.sh` | v2 base SFT，NPU 8-15 |
| `Hospitals/GMU/train/run_v2_pretrain8_resume.sh` | v2 pretrain 续跑 epoch 4-5 |
| `Hospitals/GMU/train/run_v2_base8_resume.sh` | v2 base 续跑 epoch 4-5 |
| `Hospitals/GMU/train/run.sh` | 公共入口（被上述脚本调用） |
| `Hospitals/GMU/train/sft.env` | 默认超参配置 |

---

## 五、复现方法

### 环境

```bash
ssh zhaoym@10.8.0.15
cd /data/PMAID/zhaoym/project/PMAID
```

### 复现 v1 pretrain+SFT

```bash
# 训练（约 27 分钟，16 卡）
nohup bash Hospitals/GMU/train/run_clean16.sh > /tmp/gmu_v1_pretrain.log 2>&1 &
# best checkpoint: checkpoint-54 (epoch 2)

# 推理（无 bias 过滤）
MIN_READS=0 ADAPTER_PATH=Hospitals/GMU/model/qwen3_8b_pretrain_gmu_sft_clean16/checkpoint-54 \
  bash Hospitals/GMU/eval/infer.sh

# 评测
.venv/bin/python3 Hospitals/GMU/data/process/gmu_eval.py \
  --mode eval --pred Hospitals/GMU/output/predictions_clean16_ckpt54_*.jsonl
```

### 复现 v1 base SFT

```bash
nohup bash Hospitals/GMU/train/run_base16.sh > /tmp/gmu_v1_base.log 2>&1 &
# best checkpoint: checkpoint-54 (epoch 2)

MIN_READS=0 ADAPTER_PATH=Hospitals/GMU/model/qwen3_8b_base_gmu_sft/checkpoint-54 \
  bash Hospitals/GMU/eval/infer.sh

.venv/bin/python3 Hospitals/GMU/data/process/gmu_eval.py \
  --mode eval --pred Hospitals/GMU/output/predictions_base16_ckpt54_*.jsonl
```

### 复现 v2（两组同时跑）

```bash
# 训练 epoch 1-3（约 55 分钟）
nohup bash Hospitals/GMU/train/run_v2_pretrain8.sh > /tmp/gmu_v2_pretrain8.log 2>&1 &
nohup bash Hospitals/GMU/train/run_v2_base8.sh     > /tmp/gmu_v2_base8.log     2>&1 &

# 续跑 epoch 4-5（约 35 分钟）
nohup bash Hospitals/GMU/train/run_v2_pretrain8_resume.sh > /tmp/gmu_v2_pretrain8_resume.log 2>&1 &
nohup bash Hospitals/GMU/train/run_v2_base8_resume.sh     > /tmp/gmu_v2_base8_resume.log     2>&1 &

# 查看 eval_loss 选最优 checkpoint
cat Hospitals/GMU/model/qwen3_8b_pretrain_gmu_sft_v2/checkpoint-270/trainer_state.json \
  | .venv/bin/python3 -c "
import json,sys
for e in json.load(sys.stdin)['log_history']:
    if 'eval_loss' in e:
        print(f\"ep{e['epoch']:.0f} step={e['step']} eval_loss={e['eval_loss']:.5f}\")
"

# 推理（min_reads=2 已为 infer.sh 默认值）
ADAPTER_PATH=Hospitals/GMU/model/qwen3_8b_pretrain_gmu_sft_v2/checkpoint-270 \
  bash Hospitals/GMU/eval/infer.sh

ADAPTER_PATH=Hospitals/GMU/model/qwen3_8b_base_gmu_sft_v2/checkpoint-270 \
  OUTPUT_DIR=Hospitals/GMU/model/qwen3_8b_base_gmu_sft_v2 \
  bash Hospitals/GMU/eval/infer.sh

# 评测
.venv/bin/python3 Hospitals/GMU/data/process/gmu_eval.py \
  --mode eval --pred Hospitals/GMU/output/predictions_v2_pretrain_ckpt270_*.jsonl
.venv/bin/python3 Hospitals/GMU/data/process/gmu_eval.py \
  --mode eval --pred Hospitals/GMU/output/predictions_v2_base_ckpt270_*.jsonl
```

### 关键推理参数

| 参数 | v1 | v2 | 说明 |
|---|---|---|---|
| `MAX_INPUT_TOKENS` | 6000 | 6144 | 超长样本截断阈值 |
| `MIN_READS` | 0 | 2 | reads < N 的预测病原被过滤 |
| `MAX_NEW_TOKENS` | 256 | 256 | 最大生成 token 数 |

### 自定义推理参数

```bash
# 修改 min_reads 阈值
MIN_READS=4 ADAPTER_PATH=... bash Hospitals/GMU/eval/infer.sh

# 指定特定 checkpoint
CHECKPOINT=108 bash Hospitals/GMU/eval/infer.sh

# 或完整手动指定
ADAPTER_PATH=/full/path/to/checkpoint-NNN \
PREDICTIONS_PATH=/path/to/output.jsonl \
ASCEND_RT_VISIBLE_DEVICES=0 \
  bash Hospitals/GMU/eval/infer.sh
```

---

## 六、关键发现

1. **pretrain adapter 持续有效**：v2 中 pretrain 模型 F1 始终高于 base 约 +0.08（ckpt270：0.759 vs 0.678）。

2. **v2 主要提升来自超参改进**：bfloat16 + rank=16 + lr=3e-5 + max_length=6144 对齐，train loss 从 v1 的 0.047 降至 0.036，指标全面提升。min_reads=2 仅过滤 reads=1 的预测病原，实际贡献有限（训练数据构造时细菌已按 reads≥5 筛选，真菌 reads≥3，min_reads=2 未能覆盖这些 FP）。

3. **epoch 5 pretrain 模型 Precision 大幅提升**：ckpt270 vs ckpt108：Precision 0.835 vs 0.797（+0.038），neg_acc 74.6% vs 67.8%（+6.8pp），Recall 略降（0.799 vs 0.811），整体更保守精准。

4. **base 模型仍在收敛**：epoch 5 eval_loss 0.07331，仍为历史最低，持续下降趋势明显，后续可继续训练。

5. **max_length 对齐**：v2 将训练 max_length（6144）与推理 max_input_tokens（6144）对齐，消除 v1 中 8192 vs 6000 的不匹配。

6. **min_reads 后处理的正确方向**：应按训练数据构造规则分类别设阈值（细菌≥5，真菌≥3，病毒/寄生虫不限），而非统一使用 min_reads=2。
