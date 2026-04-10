# GMU 数据集构建文档

**版本：** v1.0  
**日期：** 2026-04-05  
**脚本：** `Hospitals/GMU/scripts/build_sft_dataset.py`  
**输出：** `Hospitals/GMU/data/process/gmuSFT.{train,test}.jsonl.gz`

---

## 1. 任务定义

**输入：** 患者的临床主诉 + mNGS 检测到的全部微生物（客观测序数据）

**输出：** 临床医生认定的责任病原列表（含 reads 数）

**本质：** 从大量背景微生物中识别真正导致感染的病原体，需要模型理解 reads 量、丰度、覆盖度、样本类型、临床表现的综合语境。

---

## 2. 原始数据来源

路径：`Hospitals/GMU/data/origin/`

| 文件 | 行数 | 作用 |
|---|---|---|
| `mngs_report.csv` | 12,878 | **金标准来源**：`dna_summary`/`rna_summary` 字段含责任病原 |
| `mngs_result.csv` | 1,183,232 | **模型输入来源**：mNGS 检出所有物种的测序特征 |
| `pathogen.csv` | 1,021,218 | 不可用（`patient_id` 100% 为空） |
| `sample.csv` | 12,637 | 不可用（`dna_result`/`rna_result` 含病原名，泄露标签） |
| `patient_mapping.csv` | 4,607 | 辅助参考 |

**关联键：** `(patient_id, report_year)`

---

## 3. 数据筛选

### 3.1 字段白名单（允许进入模型输入）

**来自 `mngs_result.csv`（物种检测特征）：**

| 字段 | 说明 |
|---|---|
| `Kingdom` | 界（Bacteria / Fungi / Viruses / Parasite） |
| `Gram` | 革兰染色（G+ / G- / fun / vir / par） |
| `Genus Latin Name` | 属拉丁名（主键，缺失率 0%） |
| `Genus Chinese Name` | 属中文名（辅助，缺失率 36.8%） |
| `Genus reads` | 属级 reads 数 |
| `Genus normalization reads` | 属级标准化 reads |
| `Genus Relative Abundance` | 属相对丰度 |
| `Ranking of Genus` | 属 reads 排名 |
| `Species Latin Name` | 种拉丁名（主键，缺失率 0%） |
| `Species Chinese Name` | 种中文名（辅助，缺失率 28.9%） |
| `Species reads` | 种 reads 数 |
| `Species normalization reads` | 种标准化 reads |
| `Species Relative Abundance` | 种相对丰度 |
| `Coverage(ratio)` | 覆盖度（缺失率 1.6%） |
| `Depth` | 测序深度（缺失率 1.1%） |
| `Identity` | 序列一致性（缺失率 1.1%） |

**来自 `mngs_result.csv`（样本 QC，每样本一组）：**

| 字段 | 说明 |
|---|---|
| `Sample Type` | 样本类型（肺泡灌洗液 / 外周血 / 脑脊液等） |
| `Raw Reads` | 原始 reads 总数 |
| `No Host Rate` | 去宿主率（%） |
| `Micro Clean Ratio` | 微生物 clean 比例（%） |
| `Form QC` | 样本质控结果 |

**来自 `mngs_report.csv`（临床背景）：**

| 字段 | 说明 |
|---|---|
| `clinical_suspicion` | 临床主诉/疑诊（经验证不含病原体名，安全） |

### 3.2 明确排除的字段

| 字段 | 排除原因 |
|---|---|
| `dna_summary`, `rna_summary` | **金标准本身**，绝对泄露 |
| `dna_result`, `rna_result`（sample.csv） | 含病原体名，泄露 |
| `department`（科室） | 可能隐含专科偏向，辅助信息过强 |
| `CRR` | 算法判断，非临床金标准；取值 20+ 种极不一致 |
| `BSD-conclusion` | 算法结论（Y/N），非金标准 |
| `Detection Situation`, `SD-level` | 算法产物 |
| `BSD-Freq-mean-max-min`, `FoldChange(BSD)` | 统计量，含潜在数据泄露 |
| `source_filename` | 含患者姓名，涉及隐私 |
| `clinical_note`（sample.csv） | 部分行含病原名；且 `patient_id` 格式与主表不兼容 |

---

## 4. 金标准标签解析（dna_summary parser）

`dna_summary` / `rna_summary` 存在三种格式，需分别处理：

**格式 A — 旧式内联（约 42%）**
```
人疱疹病毒4型(EB病毒)(254)
铜绿假单胞菌 30条、大肠埃希菌 9条
嗜麦芽窄食单胞菌1535037 条          ← 病原名与reads无空格
```

**格式 B — 结构化分界（约 33%）**
```
细  菌：鲍曼不动杆菌 9条（请结合临床考虑），检出人体常见定植菌
真  菌：白色念珠菌 7233条
病  毒：人类疱疹病毒4型(EBV) 1752条、人类疱疹病毒7型 16条
寄生虫：未检出疑似病原体
```

**格式 C — 阴性（约 8%）**
```
阴性 / 未检出 / 未发现
```

**解析策略：**
1. 文本预处理：归一化空白字符，修复换行中断（如 `细\n菌：`）
2. 格式识别：检测是否含 `细菌：` / `真菌：` / `病毒：` / `寄生虫：` 分界头
3. 格式 B 先按分界头拆段，各段内用格式 A 解析器处理
4. 格式 A 解析：依次尝试 `名(reads)`、`名 reads条`（含无空格变体 `名reads条`）、`名-reads`
5. 噪音过滤：统一过滤含"定植菌"、"仅供参考"、"请结合临床考虑"、"疑似微生态"的条目
6. 多报告患者取信息量最大的一份（责任病原数最多，同等情况取日期最新）

**解析质量：**
- reads=None 仅 2.0%（均为原始 dna_summary 中本就未写 reads 的情况）
- 噪音残留：0 条

---

## 5. 数据集划分

| | 数量 | 患者数 |
|---|---|---|
| 全量可用 | 3,360 | 3,360 |
| 训练集 | 2,688（80%） | 2,688 |
| 测试集 | 672（20%） | 672 |

**划分方式：** 严格按 `patient_id` 划分，同一患者的所有年份数据不跨集，消除纵向随访泄露。随机种子 42。

---

## 6. SFT 格式

每条记录为标准三轮对话：

### System
```
你是一名经验丰富的感染科医生，正在分析患者的宏基因组二代测序（mNGS）检测报告。
你的任务是：根据患者的临床信息和mNGS检测到的病原体数据，判断哪些病原体最可能是
本次感染的责任病原，给出你的判断和理由。
注意：mNGS会检出大量背景微生物，需结合reads数量、相对丰度、覆盖度、样本类型、
临床表现等综合判断，区分真正的责任病原与定植菌/污染菌/背景菌。
```

### User
```
【临床主诉】咳嗽咳痰3天，意识障碍6天

【样本】外周血（GZ24JSA06380-AD-1D-1L-UDB-139）
  QC: 原始reads=44203572, 去宿主率=2.229%, 微生物clean比=0.0033%, 质控=3-正常
  检出物种（共19个，按种reads降序）：
  [Fungi/fun] | 属:Lasiodiplodia(属reads=58,丰度=66.667%,排名=1) | 种:Lasiodiplodia theobromae | 种reads=58 | 标准化=28 | 丰度=66.667% | 覆盖度=0.0077 | 深度=2.351 | 一致性=95.98%
  [Bacteria/G-] | 属:不动杆菌属(属reads=27,丰度=36.486%,排名=1) | 种:贝雷占不动杆菌 | 种reads=25 | 标准化=13 | 丰度=36.486% | 覆盖度=0.0258 | 深度=1.042 | 一致性=98.23%
  ...（共N行，按种reads降序，最多展示80个）
  ...（另有M个低reads物种略去）

请根据以上信息，判断本次mNGS检测中最可能的责任病原体，并说明判断依据。
```

### Assistant
```
DNA责任病原：嗜麦芽窄食单胞菌（1535037条）、流感嗜血杆菌（577条）、肺炎克雷伯菌（25条）、白念珠菌（1540507条）、人类疱疹病毒5 型(CMV)（31条）
RNA责任病原：嗜麦芽窄食单胞菌（2135条）、流感嗜血杆菌（2条）、白念珠菌（1912条）
```

阴性报告：
```
DNA责任病原：未检出责任病原
```

### 物种行格式
```
[Kingdom/Gram] | 属:中文名或拉丁名(属reads=N,丰度=X%,排名=R) | 种:中文名或拉丁名 | 种reads=N | 标准化=N | 丰度=X% | 覆盖度=X | 深度=X | 一致性=X%
```
- 物种名优先用中文名，无中文名则用拉丁名
- 属名与种名相同时不重复展示
- 每样本最多 80 个物种，按种 reads 降序排列

---

## 7. JSONL 字段说明

每行一个 JSON 对象：

| 字段 | 类型 | 说明 |
|---|---|---|
| `messages` | list | `[system, user, assistant]` 三轮对话 |
| `patient_id` | str | 患者 ID |
| `report_year` | str | 报告年份 |
| `report_date` | str | 所选报告日期（YYYYMMDD） |
| `department` | str | 科室（仅元数据，不进 user message） |
| `is_negative` | bool | 是否阴性报告（DNA 和 RNA 均无责任病原） |
| `dna_pathogens` | list | DNA 责任病原列表，每项 `{name, reads}` |
| `rna_pathogens` | list | RNA 责任病原列表，每项 `{name, reads}` |
| `n_reports` | int | 该患者-年份对的报告总数（多报告时 >1） |
| `n_samples` | int | 该患者-年份对的样本数 |

---

## 8. 最终统计

| 指标 | 数值 |
|---|---|
| 训练集样本数 | 2,688 |
| 测试集样本数 | 672 |
| 训练集大小 | 10.3 MB（压缩） |
| 测试集大小 | 2.6 MB（压缩） |
| DNA 阳性比例 | 2,677 / 3,360（79.7%） |
| RNA 阳性比例 | 824 / 3,360（24.5%） |
| 标签泄露检查 | 通过 |
| 噪音残留 | 0 条 |
| reads=None 比例 | 2.0%（原始数据本身缺失） |
