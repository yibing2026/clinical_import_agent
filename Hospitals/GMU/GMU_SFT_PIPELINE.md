# GMU mNGS → SFT 数据集构建全流程

**日期**: 2026-04-06
**任务**: 责任病原检出 SFT 微调数据集
**最终输出**: 4,285 条脱敏训练样本，格式兼容 ms-swift / LLaMA-Factory

---

## 一、数据来源

### 数据库信息

| 项目 | 内容 |
|---|---|
| 数据库地址 | nas.biochao.cc（PostgreSQL） |
| 数据库名 | PMAID-GMU |
| 有效表 | `mngs_result`（检测结果）、`mngs_report`（临床报告） |
| 服务器 | zhaoym@10.8.0.15 |
| 工作目录 | `/data/PMAID/zhaoym/project/PMAID/Hospitals/GMU/` |

### 原始表结构

**mngs_report**（5,306 行）：每行代表一份临床报告
- `patient_id`：患者内部 ID
- `report_date`：报告日期（YYYYMMDD）
- `dna_summary`：DNA 检测结果文本（含责任病原名称及 reads 数）
- `rna_summary`：RNA 检测结果文本
- `clinical_suspicion`：临床诊断怀疑（症状描述）
- `patient_name`、`department`、`inpatient_id`：**脱敏字段，SFT 数据中禁止出现**

**mngs_result**（1,183,232 行）：每行代表一个样本中一种检出物种
- `Sample`：样本 ID（格式见第四节）
- `patient_id`：患者 ID（与 mngs_report 关联）
- `Kingdom`：界（Bacteria / Fungi / Viruses / Parasite）
- `Species Chinese Name`、`Species Latin Name`：物种中文/拉丁名
- `Species reads`：该物种 reads 数
- `Species normalization reads`：标准化 reads
- `Coverage(ratio)`：基因组覆盖率
- `BSD-conclusion`：背景噪声结论（N=高于背景/真实检出，Y=背景噪声）
- `Sample Type`：样本类型（外周血 / 肺泡灌洗液 / 脑脊液 等）

### 数据导出

```bash
# 通过 PostgreSQL 导出到服务器 CSV
python3 export_db.py  # 使用 psycopg2 连接 nas.biochao.cc
```

导出目录：`/data/PMAID/zhaoym/project/PMAID/Hospitals/GMU/data/raw_db/`

---

## 二、Gold Label 构建

### 问题

mngs_result 中所有物种均为原始检出，其中 >99% 是背景噪声或定植菌，真正的"责任病原"（致病微生物）信息仅存于 mngs_report 的 `dna_summary` / `rna_summary` 文本字段中。

### 方案：解析 summary 文本

summary 格式为自由文本，例如：
```
细 菌：铜绿假单胞菌 851 条、阴沟肠杆菌复合群 31 条
真 菌：耶氏肺孢子菌 2685 条
病 毒：人类疱疹病毒5型(CMV) 3393 条、人类疱疹病毒4型(EBV) 842 条
```

**解析流程**（`/tmp/gmu_pipeline.py`）：
1. 正则提取 `(物种名, reads数)` 对
2. 名称标准化：压缩空格、80+ 条别名映射（如 `人疱疹` → `人类疱疹`，`假丝酵母` ↔ `念珠菌`）
3. 将解析出的病原名与 mngs_result 的 `Species Chinese Name` 匹配
4. 匹配成功 → `is_pathogen = True`

**结果**：
- 总病原标注：10,251 条（占 118 万行的 0.87%）
- 名称匹配率：~95%（剩余 5% 为极罕见缩写或手写变体）

### label_confidence 分级

| 级别 | 定义 | 患者数 |
|---|---|---|
| high | 患者仅有 1 份报告（单次诊断） | 2,735 |
| medium | 患者有多份报告（同年多次诊断） | 624 |
| unknown | 患者有检测数据但无报告 | 455 |

**决策**：丢弃 unknown（455 患者，132,744 行），保留 high + medium。

---

## 三、上下文长度分析与过滤方案

### 原始物种数规模（过滤前）

| 分位数 | 物种数/样本 | 估算 Token（×40）|
|---|---|---|
| P50（中位） | 95 种 | 3,800 tok |
| P90 | 410 种 | 16,400 tok |
| P99 | 1,210 种 | 48,394 tok |

> 32k token 窗口也只能覆盖 97.2% 的样本，必须过滤。

### 为什么不能统一按 reads 截断

病毒病原中 **34% 的 reads < 5**（CMV reads=4 即可确诊），统一 reads≥5 会丢失约 1/3 的病毒病原。必须按界分层处理。

### 方案A（最终采用）

| Kingdom | 过滤规则 |
|---|---|
| 细菌 | BSD=N + reads≥5 → 每 Sample 取 reads 最高 Top 30 |
| 真菌 | BSD=N + reads≥3 → 每 Sample 取 reads 最高 Top 20 |
| 病毒 | BSD=N，全保留（每样本中位仅 2 种） |
| 寄生虫 | BSD=N，全保留（每样本中位仅 1 种） |

> Coverage(ratio) **不做硬过滤**，保留为输入特征。原因：对病毒来说非病原物种的 Coverage 反而高于病原（反向关系），用 Coverage 过滤病毒会增加假阴性。

**方案A过滤效果**：
- 原始行数：1,041,825 → 过滤后：176,980（压缩至 17%）
- 病原保留率：87.1%
- 损失原因：reads 极低的细菌/真菌（临床意义有限）

---

## 四、Sample ID 解析与批次-报告对齐

### 关键发现

mngs_result 中没有采样日期列。但 Sample ID 本身编码了批次时序：

```
格式：{机构码}{YY}JS[A]{NNNNN}-{类型后缀}

示例：
  GZ24JSA06354-AD-DH-1D-1L-UDB-173  →  批次键: GZ24JSA06354
  GZ24JSA06368-AD-1D-1L-UDB-71      →  批次键: GZ24JSA06368
  22JS009811-1RL-UDB-139             →  批次键: 22JS009811
  MAX59243-1DL-DH-UDB-109            →  批次键: MAX59243
```

**规律**：
- 同一批次键下的多个 Sample（如 GZ24JSA06354-1D 和 GZ24JSA06354-1R）属于同一次采样事件（DNA/RNA 双管）
- 同一患者的不同批次键，按字符串升序排列 = 时间先后顺序

**已观察到的机构前缀格式**（5种）：

| 前缀格式 | 行数 | 示例 |
|---|---|---|
| `GZ{YY}JSA{N}` | 737,810 | GZ24JSA06354 |
| `{YY}JS{N}` | 233,293 | 22JS009811 |
| `MBX{N}` | 36,824 | MBX69289 |
| `MAX{N}` | 24,352 | MAX59243 |
| `GZMAX{N}` | 6,208 | GZMAX12345 |

### 批次-报告对齐算法

```python
# 1. 提取批次键
batch_key = sample_id.split('-')[0]  # 取第一个'-'前的部分

# 2. 患者内升序排名
# 同一患者的批次键按字符串升序排列 → batch_rank: 0, 1, 2, ...

# 3. 报告按 report_date 升序排名
# 同一患者的报告按日期升序 → report_rank: 0, 1, 2, ...

# 4. 对齐：batch_rank i → report_rank i（1:1 映射）
```

**验证示例**（patient_id=4）：
```
批次 GZ24JSA06354 (rank=0) → 报告 20240330 (rank=0)  ✓
批次 GZ24JSA06368 (rank=1) → 报告 20240404 (rank=1)  ✓
```

---

## 五、SFT 数据集构建

### 构建单元

**每次采样事件（同一批次键下的所有 Sample） = 一条 SFT 训练数据**

- 输入：该批次所有样本经方案A过滤后的物种列表（按样本类型分组展示）
- 输出：**结构化责任病原列表**（由 `is_pathogen=True` 行直接构建，非自由文本）

### 输出格式（结构化）

```
【责任病原】
细菌：物种名(reads)、物种名(reads)
真菌：物种名(reads)
病毒：物种名(reads)
寄生虫：无
```

阴性样本：
```
【责任病原】
阴性
```

**设计原因**：
- 输出完全来自输入中 `is_pathogen=True` 的物种，无幻觉风险
- 固定格式 → eval 只需一行正则，无需复杂文本解析
- reads 数保留在输出中，模型可学习 reads 量级与致病判断的关联

### 脱敏规则

| 字段 | 处理方式 |
|---|---|
| `patient_name` | 全局替换为 `患者` |
| `department` | 完全排除，不出现在任何字段 |
| `inpatient_id` | 完全排除 |
| `patient_id` | 仅作内部 key，不写入 SFT 文本 |
| `clinical_suspicion` | 保留（症状描述，无身份信息） |

脱敏验证：全量扫描 4,285 条，0 处 PII。

### 最终数据集统计

| 指标 | 值 |
|---|---|
| **总条数** | **4,285** |
| 训练集 / 测试集 | 3,428 / 857（8:2，按时间划分） |
| 涉及患者 | 3,355 |
| high confidence | 2,847 条 |
| medium confidence | 1,438 条 |
| 阳性（有责任病原） | 2,985 条 |
| 阴性（无检出） | 1,300 条 |
| 输入物种数/条 中位 | 39 种（≈1,560 tok） |
| 输入物种数/条 P90 | 80 种（≈3,200 tok） |
| 输入物种数/条 max | 205 种（≈8,200 tok） |
| 输出病原数/阳性条 中位 | 1 种 |
| 输出病原数/阳性条 P90 | 5 种 |
| **≤4k token 覆盖率** | **95.8%** |
| **≤8k token 覆盖率** | **100.0%** |

### 时间划分

- 训练集：2021-07-24 ～ 2025-06-14
- 测试集：2025-06-16 ～ 2026-01-28

### 输出文件

```
/data/PMAID/zhaoym/project/PMAID/Hospitals/GMU/data/process/
  sft_train.jsonl        3,428 条  14.7 MB  (含 _meta 字段)
  sft_test.jsonl           857 条   3.2 MB  (含 _meta 字段)
  sft_train_clean.jsonl  3,428 条  14.3 MB  (仅 messages，可直接用于微调)
  sft_test_clean.jsonl     857 条   3.1 MB  (仅 messages，可直接用于微调)
```

### Swift 微调命令

```bash
CUDA_VISIBLE_DEVICES=0 swift sft \
  --model Qwen/Qwen3-8B \
  --dataset .../sft_train_clean.jsonl \
  --val_dataset .../sft_test_clean.jsonl \
  --train_type lora \
  --torch_dtype bfloat16 \
  --num_train_epochs 3 \
  --per_device_train_batch_size 2 \
  --gradient_accumulation_steps 8 \
  --learning_rate 1e-4 \
  --max_length 4096 \
  --lora_rank 16 \
  --output_dir ./output/gmuid-qwen3-8b
```

---

## 六、模型评估方案

### 评估指标

结构化输出使得评估极为简单，核心指标为**物种级别 Precision / Recall / F1**。

#### 解析函数

```python
import re

def parse_output(text: str) -> set[str]:
    """从结构化输出中提取病原名集合"""
    if '阴性' in text and re.search(r'【责任病原】\s*阴性', text):
        return set()
    return {m.group(1).strip()
            for m in re.finditer(r'([^\n：、(（\s][^(（\n]*?)\s*[（(](\d+)[)）]', text)}

def compute_f1(pred_text: str, ref_text: str) -> dict:
    pred = parse_output(pred_text)
    ref  = parse_output(ref_text)
    # 双阴性
    if not ref and not pred:
        return {'f1': 1.0, 'precision': 1.0, 'recall': 1.0}
    tp = len(pred & ref)
    p  = tp / len(pred) if pred else 0.0
    r  = tp / len(ref)  if ref  else 0.0
    f1 = 2*p*r/(p+r)   if p+r  else 0.0
    return {'f1': f1, 'precision': p, 'recall': r, 'tp': tp,
            'fp': len(pred)-tp, 'fn': len(ref)-tp}
```

#### 批量评估

```python
# predictions.jsonl：每行 {"prediction": "..."}
# 与 sft_test.jsonl 行数对应

refs  = [json.loads(l)['messages'][2]['content'] for l in open('sft_test.jsonl')]
preds = [json.loads(l)['prediction']             for l in open('predictions.jsonl')]

results = [compute_f1(p, r) for p, r in zip(preds, refs)]

# 阳性样本 F1
pos = [x for x, r in zip(results, refs) if parse_output(r)]
print(f"Precision: {sum(x['precision'] for x in pos)/len(pos):.3f}")
print(f"Recall:    {sum(x['recall']    for x in pos)/len(pos):.3f}")
print(f"F1:        {sum(x['f1']        for x in pos)/len(pos):.3f}")

# 阴性准确率
neg_pairs = [(p,r) for p,r in zip(preds,refs) if not parse_output(r)]
neg_acc = sum(1 for p,_ in neg_pairs if not parse_output(p)) / len(neg_pairs)
print(f"阴性准确率: {neg_acc:.3f}")
```

### 评估脚本

```bash
python /data/.../process/gmu_eval.py --mode eval --pred predictions.jsonl
```

---

## 七、已知局限性

| 问题 | 规模 | 说明 |
|---|---|---|
| BSD=Y 中的病原 | 419 条（占总病原 4.1%） | 全为细菌，主要在肺泡灌洗液；被 BSD 滤掉但实际是病原 |
| 病毒 reads 极低 | 34% 病毒病原 reads < 5 | 已通过不设 reads 下限全保留病毒来解决 |
| 批次-报告数量不匹配 | 124 条（2.9%） | 批次数 > 报告数时，超出批次回退到最新报告 |
| 物种无中文名 | 约 30% 条目 | 已用 `-` 代替，模型输入只含拉丁名 |
| label_confidence=unknown 患者 | 455 人 | 有检测数据但无临床报告，已丢弃 |

---

## 八、数据示例

以下为一条完整的训练样本（JSON 格式）。

### 阳性样本示例（肺泡灌洗液，多种病原）

```json
{
  "messages": [
    {
      "role": "system",
      "content": "你是一位专业的感染病学临床顾问，专注于宏基因组二代测序（mNGS）检测结果的临床解读。\n给定某次就诊采样的 mNGS 检测数据（物种 reads 数、标准化 reads、覆盖率 Coverage、背景噪声结论 BSD），请判断责任病原并以如下格式输出：\n\n【责任病原】\n细菌：物种名(reads)、物种名(reads)  （无则填无）\n真菌：物种名(reads)\n病毒：物种名(reads)\n寄生虫：物种名(reads)\n\n如全部阴性则输出：\n【责任病原】\n阴性"
    },
    {
      "role": "user",
      "content": "**临床背景**: 咳嗽、发热10天，免疫抑制状态\n\n**mNGS 检测数据（方案A过滤后）**:\n\n### 样本 [肺泡灌洗液]\n\n**细菌**\n| 物种（中文） | 物种（拉丁） | reads | norm_reads | 覆盖率 | BSD |\n|---|---|---|---|---|---|\n| 产黑色素普雷沃菌 | Prevotella melaninogenica | 2530 | 1221 | 3.895 | N |\n| 肺炎链球菌 | Streptococcus pneumoniae | 1602 | 773 | 3.070 | N |\n| 铜绿假单胞菌 | Pseudomonas aeruginosa | 851 | 411 | 1.234 | N |\n| 阴沟肠杆菌复合群 | Enterobacter cloacae complex | 31 | 15 | 0.042 | N |\n\n**真菌**\n| 物种（中文） | 物种（拉丁） | reads | norm_reads | 覆盖率 | BSD |\n|---|---|---|---|---|---|\n| 耶氏肺孢子菌 | Pneumocystis jirovecii | 2685 | 1295 | 5.120 | N |\n\n**病毒**\n| 物种（中文） | 物种（拉丁） | reads | norm_reads | 覆盖率 | BSD |\n|---|---|---|---|---|---|\n| 人类疱疹病毒5型 | Human betaherpesvirus 5 | 3393 | 1637 | 0.825 | N |\n| 人类疱疹病毒4型 | Human gammaherpesvirus 4 | 842 | 406 | 0.312 | N |\n| 人类疱疹病毒1型 | Human alphaherpesvirus 1 | 4 | 2 | 0.003 | N |\n| 人腺病毒C型 | Human mastadenovirus C | 4 | 2 | 0.001 | N |\n| 人类疱疹病毒7型 | Human betaherpesvirus 7 | 3 | 1 | 0.001 | N |"
    },
    {
      "role": "assistant",
      "content": "【责任病原】\n细菌：铜绿假单胞菌(851)、阴沟肠杆菌复合群(31)\n真菌：耶氏肺孢子菌(2685)\n病毒：人类疱疹病毒5型(3393)、人类疱疹病毒4型(842)、人类疱疹病毒1型(4)\n寄生虫：无"
    }
  ]
}
```

### 阴性样本示例（外周血，无病原）

```json
{
  "messages": [
    {
      "role": "system",
      "content": "你是一位专业的感染病学临床顾问，专注于宏基因组二代测序（mNGS）检测结果的临床解读。\n给定某次就诊采样的 mNGS 检测数据（物种 reads 数、标准化 reads、覆盖率 Coverage、背景噪声结论 BSD），请判断责任病原并以如下格式输出：\n\n【责任病原】\n细菌：物种名(reads)、物种名(reads)  （无则填无）\n真菌：物种名(reads)\n病毒：物种名(reads)\n寄生虫：物种名(reads)\n\n如全部阴性则输出：\n【责任病原】\n阴性"
    },
    {
      "role": "user",
      "content": "**mNGS 检测数据（方案A过滤后）**:\n\n### 样本 [外周血]\n\n**细菌**\n| 物种（中文） | 物种（拉丁） | reads | norm_reads | 覆盖率 | BSD |\n|---|---|---|---|---|---|\n| 表皮葡萄球菌 | Staphylococcus epidermidis | 12 | 8 | 0.023 | N |\n| 痤疮丙酸杆菌 | Cutibacterium acnes | 8 | 5 | 0.015 | N |"
    },
    {
      "role": "assistant",
      "content": "【责任病原】\n阴性"
    }
  ]
}
```

---

*文档生成于 2026-04-06，对应脚本: `/tmp/gmu_sft_v5.py`*
