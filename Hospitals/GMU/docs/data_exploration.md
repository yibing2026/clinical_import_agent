# GMU 数据集探索报告

**日期：** 2026-04-05  
**数据路径：** `/data/PMAID/zhaoym/project/PMAID/Hospitals/GMU/data/origin/`

---

## 1. 数据文件概览

| 文件 | 行数（含表头） | 说明 |
|---|---|---|
| `mngs_report.csv` | 12,879 | 每行一份临床报告（含dna_summary/rna_summary，即**金标准标签来源**） |
| `mngs_result.csv` | 1,183,233 | mNGS仪器检出的所有物种，每行一个物种检测条目（**模型输入来源**） |
| `pathogen.csv` | 1,021,219 | 病原体表，与mngs_result结构相近，但patient_id全部为空，**不可用** |
| `patient_mapping.csv` | 4,608 | patient_id → report_year 映射 |
| `sample.csv` | 12,637 | 样本信息表，含dna_result/rna_result（**含泄露字段，禁止用于输入**） |

---

## 2. 表结构详解

### 2.1 mngs_report.csv（金标准来源）

| 字段 | 说明 | 用途 |
|---|---|---|
| `patient_id` | 患者数字ID | 关联键 |
| `report_year` | 报告年份 | 关联键 |
| `report_date` | 报告日期（YYYYMMDD） | 区分同年多次就诊 |
| `inpatient_id` | 住院号（P/G前缀字母格式） | 仅用于溯源，不作为关联键 |
| `department` | 科室 | 可用作输入特征 |
| `clinical_suspicion` | 临床主诉/疑诊 | **可用作输入特征**（不含病原体名） |
| `dna_summary` | DNA检测报告摘要 | **金标准标签来源，禁止进入模型输入** |
| `rna_summary` | RNA检测报告摘要 | **金标准标签来源，禁止进入模型输入** |

### 2.2 mngs_result.csv（模型输入来源）

关联键：`(patient_id, report_year)`（注意：无report_date字段，关联精度到年）

**可用输入字段（65列中筛选）：**

| 字段 | 说明 | 缺失率 |
|---|---|---|
| `Kingdom` | 界（Bacteria/Fungi/Viruses/Parasite） | 0% |
| `Gram` | 革兰染色（G+/G-/fun/vir/par等） | 0% |
| `Genus Latin Name` | 属拉丁名 | 0% |
| `Genus Chinese Name` | 属中文名 | **36.8%**（优先用拉丁名） |
| `Genus reads` | 属级reads数 | 0% |
| `Genus normalization reads` | 属级标准化reads | 0% |
| `Genus Relative Abundance` | 属相对丰度 | 0% |
| `Ranking of Genus` | 属reads排名 | 0% |
| `Species Latin Name` | 种拉丁名 | 0% |
| `Species Chinese Name` | 种中文名 | **28.9%**（优先用拉丁名） |
| `Species reads` | 种reads数 | 0% |
| `Species normalization reads` | 种标准化reads | 0% |
| `Species Relative Abundance` | 种相对丰度 | 0.1% |
| `Coverage(ratio)` | 覆盖度 | 1.6% |
| `Depth` | 测序深度 | 1.1% |
| `Identity` | 序列一致性 | 1.1% |
| `Sample Type` | 样本类型 | 0% |
| `Raw Reads` | 原始reads总数（样本QC） | 0% |
| `No Host Rate` | 去宿主率（样本QC） | 0% |
| `Micro Clean Ratio` | 微生物clean比例（样本QC） | 0% |
| `Form QC` | 样本质控结果 | 0% |

**禁止进入输入的字段（含泄露或不可靠算法标签）：**

| 字段 | 原因 |
|---|---|
| `CRR` | 算法判断标签，非金标准；格式极不一致（20+种取值） |
| `BSD-conclusion` | 算法结论（Y/N），非金标准 |
| `Detection Situation` | 算法检出情况 |
| `SD-level` | 算法评级 |
| `BSD-Freq-mean-max-min` | 历史频率统计，可能含数据泄露 |
| `FoldChange(BSD)` | 算法统计量 |
| `source_filename` | 含患者姓名，涉及隐私 |

### 2.3 sample.csv（禁止用于输入）

| 字段 | 说明 | 是否泄露 |
|---|---|---|
| `dna_result` | 含病原体名+reads（格式：病原名_reads数） | **是，严重泄露** |
| `rna_result` | 同上 | **是，严重泄露** |
| `clinical_note` | 临床备注 | 部分含病原名（如"化脓性链球菌"），建议不用 |

**注意：** sample.csv的patient_id格式为住院号（P/G前缀），与mngs_result中的数字patient_id不同，**无法直接关联**，需经inpatient_id → patient_id转换。

### 2.4 pathogen.csv（不可用）

- patient_id字段 100% 为空（1,021,218/1,021,218行均为空）
- 无法关联到患者，**整张表不可用**

---

## 3. 关联分析

### 3.1 Join Key

唯一可靠的关联键：`(patient_id, report_year)`

```
mngs_report 唯一关联键数量：4,152
mngs_result 唯一关联键数量：3,815
两表均有：3,360（可用于有监督学习）
仅report无result：792（无输入特征，不可训练）
仅result无report：455（无标签，不可训练）
```

**有效数据量：3,360 个患者-年份对**，对应 ~10,700+ 份报告。

### 3.2 关联精度问题

- mngs_result 无 `report_date` 字段，只有 `report_year`
- 一个患者同年可能有多次mNGS检测（同年多个样本）
- **处理策略：** 同一 (patient_id, report_year) 的所有result行合并作为该年的完整检测结果

---

## 4. 标签分析（dna_summary/rna_summary）

### 4.1 总体分布

```
总报告数：5,306（含多报告患者-年份对展开后）
空值：28（0.5%）
阴性（无检出）：389（7.3%）
有病原体：4,889（92.2%）
```

### 4.2 格式类型

dna_summary存在3种主要格式，需要分别解析：

**格式A：旧式内联（42.2%）**
```
人疱疹病毒4型(EB病毒)(254)
肺炎克雷伯氏菌(1)
铜绿假单胞菌 30条、大肠埃希菌 9条
惠普尔养障体-324
```

**格式B：结构化分界（32.7%）**
```
细  菌：鲍曼不动杆菌 9条（请结合临床考虑），检出人体常见定植菌
真  菌：白色念珠菌 7233条
病  毒：人类疱疹病毒4型(EBV) 1752条、人类疱疹病毒7型 16条
寄生虫：未检出疑似病原体
```

**注意：** 部分格式B存在换行中断（`细\n菌：`）和不一致空格（`细 菌`/`细  菌`），解析时需normalize。

**格式C：其他（17.2%）**
- 混合格式（无分界头，但有条数）
- 特殊备注（如"仅供参考"）

### 4.3 多报告患者

```
1份报告/年：3,345个患者-年（80.5%）
2份报告/年：610个（14.7%）
3份报告/年：131个（3.2%）
4+份报告/年：66个（1.6%，最多20份）
```

多报告的原因：
1. 同一患者同年不同日期多次送检（不同sample type）
2. 同日期的报告有不同精度的格式（旧式+结构化混合）

**处理策略：** 以最新日期/信息量最大的报告作为金标准；所有样本合并为输入。

### 4.4 标签-检测匹配率

基于简单字符串匹配（dna_summary病原名 vs mngs_result Species Chinese Name）：
- **78.2%** 的dna_summary病原名能在mngs_result中找到对应物种
- 22%不匹配原因：命名变体（"肺炎克雷伯氏菌" vs "肺炎克雷伯菌"）、属名 vs 种名混用

---

## 5. 输入特征分析

### 5.1 样本类型分布（Top 10）

| 样本类型 | 检测条目数 | 比例 |
|---|---|---|
| 肺泡灌洗液 | 340,641 | 28.8% |
| 外周血 | 272,324 | 23.0% |
| 脑脊液 | 119,904 | 10.1% |
| 新鲜组织 | 110,594 | 9.3% |
| 痰液 | 57,977 | 4.9% |
| 腹透液 | 51,070 | 4.3% |
| 纤支镜冲洗液 | 42,030 | 3.6% |
| 胸腔积液 | 27,527 | 2.3% |
| 腹膜透析液 | 17,844 | 1.5% |
| 胸水 | 15,512 | 1.3% |

### 5.2 每样本检出物种数分布

- 中位数约 ~30–60 个物种/样本
- 范围：2–几百个物种

### 5.3 Kingdom分布

```
Bacteria：935,610（79.1%）
Fungi：204,823（17.3%）
Parasite：23,665（2.0%）
Viruses：19,134（1.6%）
```

---

## 6. 数据质量问题与处理策略

| 问题 | 严重性 | 处理策略 |
|---|---|---|
| pathogen.csv 无patient_id | 高 | 完全弃用此表 |
| sample.csv的dna_result/rna_result含病原名 | 高（标签泄露） | 禁止进入输入 |
| 现有SFT数据集包含dna_summary输入 | 高（标签泄露） | 重建数据集 |
| mngs_result无report_date，关联精度到年 | 中 | 接受：同年样本全部合并 |
| 792份报告无对应result数据 | 中 | 过滤掉，不可用 |
| 36.8%的Genus Chinese Name缺失 | 中 | 用Latin Name为主，Chinese Name为辅 |
| dna_summary格式不一致（3种格式） | 中 | 写robust parser，覆盖3种格式 |
| 22%的病原名命名变体无法精确匹配 | 中 | 用属名/normalize进行fuzzy match |
| 多报告患者（多dna_summary） | 低 | 聚合策略：取最新报告或全部合并 |
| CRR字段取值极不一致（20+种） | 低（已排除） | 不用CRR |

---

## 7. 数据集构建决策

### 7.1 任务定义

```
输入：
  - 科室（department）
  - 临床主诉（clinical_suspicion，无病原名，安全）
  - 样本类型列表
  - mNGS检测结果表：
    [Kingdom, Gram, Species Latin Name, Species Chinese Name,
     Genus Latin Name, Genus Chinese Name,
     Species reads, Species normalization reads, 
     Species Relative Abundance, Coverage, Depth, Identity,
     Genus reads, Genus Relative Abundance, Ranking of Genus]
  - 样本QC指标：[Raw Reads, No Host Rate, Micro Clean Ratio, Form QC]

输出（gold label）：
  - 责任病原列表（从dna_summary + rna_summary解析）
  - 是否为阴性报告（is_negative）
```

### 7.2 数据集划分

```
有效患者-年份对：3,360
按 patient_id 划分（避免同一患者跨集）：
  训练集：~2,688对（80%）
  测试集：~672对（20%）
```

### 7.3 需要重建/清理的文件

| 文件 | 操作 |
|---|---|
| `data/process/gmu_pathogen_detection_sft.jsonl` | 删除（含标签泄露） |
| `data/process/gmu_pathogen_detection_sft_train.jsonl` | 删除 |
| `data/process/gmu_pathogen_detection_sft_test.jsonl` | 删除 |
| `data/process/gmu_pathogen_detection.jsonl` | 删除 |
| `data/gmuRawReportSFT.jsonl.gz`（data/） | 保留（输入不含dna_summary，无泄露） |
| `scripts/build_gmu_binary_full_dataset.py` | 删除 |
| `scripts/build_gmu_binary_highconf_sft_dataset.py` | 删除 |
| `scripts/build_gmu_weak_sft_dataset.py` | 删除 |
| `scripts/build_gmu_raw_report_sft_dataset.py` | 保留（无泄露，可参考） |
| `infer/config/hospitals/gmu/test10.env` | 删除（对应已删数据集） |

---

## 8. 附：年份分布

```
mngs_report: 2021(1104) 2022(1234) 2023(826) 2024(903) 2025(1064) 2026(171) 其他(4)
mngs_result: 2021(143887) 2022(400379) 2023(251035) 2024(197262) 2025(162014) 2026(28655)
```

2022年数据量最大；2026年数据（171份报告）推测为未来数据，需关注时间泄露问题（测试集应仅用最新年份）。
