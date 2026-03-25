# PUMCH mNGS 临床数据导入项目 - 完整文档

## 一、项目概述

本项目将北京协和医院（PUMCH）50例脑脊液样本的临床数据及mNGS检测结果导入 PMAID-PUMCH 数据库，包含两个核心表：
- `sample` - 样本临床信息表（50条记录）
- `pathogen` - 病原体检测结果表（30,898条记录）

---

## 二、数据来源

### 2.1 临床数据
| 项目 | 说明 |
|-----|------|
| **文件名** | `CSF-50例-to华大.xls` |
| **样本数量** | 50 例 |
| **数据列数** | 176 列 |
| **样本类型** | 脑脊液（全部） |
| **数据时间** | 2024年12月 - 2025年1月 |

### 2.2 mNGS检测结果
| 项目 | 说明 |
|-----|------|
| **数据来源** | `数据导出20260325final/` 目录 |
| **文件格式** | `.all.anno`（TSV格式，47列） |
| **文件数量** | 44 个文件 |
| **总记录数** | 30,898 条病原体记录 |
| **覆盖样本** | 44 个样本（与临床数据对应） |

---

## 三、数据库连接配置

### 3.1 环境变量（.env）
```
PD_USER=bot
PD_PASSWORD=870c156ec4081cbbc7a2a9ac
PD_HOST=nas.biochao.cc
PD_PORT=5432
PD_NAME=PMAID-PUMCH
```

### 3.2 数据库列表
服务器上已存在以下 PMAID 相关数据库：
- `pmaid` - 标准主数据库（参考模板）
- `PMAID-PUMCH` - 本项目目标数据库
- `PMAID-PU3H`、`PMAID-GMU`、`PMAID-FDZS` 等其他医院数据库

---

## 四、表结构设计与实现

### 4.1 设计原则
- 与 `pmaid` 标准数据库表结构**完全一致**
- 使用相同字段名，避免歧义和冗余
- 保留所有标准字段，即使暂时为空

### 4.2 sample 表（样本临床信息）

```sql
CREATE TABLE sample (
    id SERIAL PRIMARY KEY,
    UUID TEXT,
    Stype TEXT,                           -- 样本类型英文
    StypeChinese TEXT,                    -- 样本类型中文（脑脊液）
    Atype TEXT,                           -- 既往史/附加信息
    Gender TEXT,                          -- 性别（男/女）
    Age TEXT,                             -- 年龄（如"37岁"）
    Symptom TEXT,                         -- 症状/主诉
    Diagnose TEXT,                        -- 临床诊断
    AntiInfectiveDrugs TEXT,              -- 抗感染药物
    type TEXT,
    chulie_ok TEXT,
    beijing_ok TEXT,
    Sample TEXT,                          -- 样本编号（唯一标识）
    Chip TEXT,                            -- 芯片信息
    Lane TEXT,                            -- 测序 Lane
    WbcBlood TEXT,                        -- 血常规白细胞
    WbcCfs TEXT,                          -- 脑脊液白细胞
    WbcPleuroperitonealFluids TEXT,       -- 胸腹水白细胞
    CultureResult TEXT,                   -- 培养结果
    Pooling TEXT,
    Fq_path TEXT,                         -- FASTQ 路径
    Index1 TEXT,                          -- 索引1
    Index2 TEXT,                          -- 索引2
    Sub_library TEXT,                     -- 子文库
    Pnum TEXT,
    SampleVolume TEXT,                    -- 样本体积
    Name TEXT,                            -- 患者姓名
    OriginalSampleNo TEXT,                -- 原始样本号
    CRP TEXT,                             -- C反应蛋白
    PCT TEXT,                             -- 降钙素原
    IdentificationResult TEXT,            -- 鉴定结果
    MirrorResult TEXT,                    -- 镜检结果
    FocusOn TEXT,
    Hospital TEXT,                        -- 医院标识（PUMCH）
    Department TEXT,                      -- 送检科室
    Doctor TEXT,                          -- 送检医生
    SampleDate TEXT,                      -- 样本采集日期
    ReceiveTime TEXT,                     -- 样本接收时间
    HospitalizationNo TEXT,               -- 住院号/患者ID
    bedNo TEXT,                           -- 床号
    version TEXT,                         -- 版本
    zhikong INTEGER,                      -- 质控
    dataSet TEXT,                         -- 数据集
    jiedu TEXT,                           -- 解读
    region INTEGER,
    RemoveHost TEXT                       -- 去宿主
);
```

**导入记录数**: 50 条

### 4.3 pathogen 表（病原体检测结果）

```sql
CREATE TABLE pathogen (
    id SERIAL PRIMARY KEY,
    sample TEXT,                          -- 样本编号
    type TEXT,                            -- 病原体类型
    species TEXT,                         -- 物种拉丁名
    chinese TEXT,                         -- 物种中文名
    genus TEXT,                           -- 属拉丁名
    genus_chinese TEXT,                   -- 属中文名
    re_abu REAL,                          -- 种相对丰度
    re_abu_genus REAL,                    -- 属相对丰度
    identity REAL,                        -- 鉴定相似度
    sdaar REAL,                           -- 种标准化所有比对序列数
    sdsar REAL,                           -- 种标准化特异比对序列数
    sdaarg REAL,                          -- 属标准化比对序列数
    sdsarg REAL,                          -- 属标准化特异比对序列数
    aar INTEGER,                          -- 种所有比对序列数
    sar INTEGER,                          -- 种特异比对序列数
    aarg INTEGER,                         -- 属比对序列数
    sarg INTEGER,                         -- 属特异比对序列数
    coverage TEXT,                        -- 覆盖度
    cov_rate REAL,                        -- 覆盖百分比
    depth REAL,                           -- 深度
    predict_depth REAL,                   -- 预测深度
    depth_rate REAL,                      -- 深度比率
    abs_abu REAL,                         -- 种绝对丰度
    abs_abu_genus REAL,                   -- 属绝对丰度
    gram TEXT,                            -- 革兰氏染色
    confidence REAL,                      -- 鉴定置信度
    specific_index REAL,                  -- 特异性指数
    reads_index REAL,                     -- Reads覆盖指数
    depth_index REAL,                     -- 深度均匀性指数
    dispersion_index REAL,                -- 离散均匀性指数
    dispersion_cv REAL,                   -- 覆盖度变异系数
    bar INTEGER,                          -- 高质量比对序列数
    barg INTEGER,                         -- 属高质量比对序列数
    sdbar INTEGER,                        -- 标准化高质量比对序列数
    sdbarg INTEGER,                       -- 属标准化高质量比对序列数
    aar_identity REAL,                    -- 全序列一致性
    bar_identity REAL,                    -- 高质量序列一致性
    sar_identity REAL,                    -- 特异序列一致性
    aar_similarity REAL,                  -- 全序列相似度
    bar_similarity REAL,                  -- 高质量序列相似度
    sar_similarity REAL,                  -- 特异序列相似度
    aar_len REAL,                         -- 全序列平均长度
    bar_len REAL,                         -- 高质量序列平均长度
    sar_len REAL,                         -- 特异序列平均长度
    abu_reads INTEGER,                    -- 种水平reads丰度
    abu_reads_genus INTEGER,              -- 属水平reads丰度
    abu_reads_kingdom INTEGER,            -- 界水平reads丰度
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**导入记录数**: 30,898 条

**病原体类型分布**:
| 类型 | 数量 | 占比 |
|-----|------|------|
| bacteria | 28,357 | 91.8% |
| fungi | 2,069 | 6.7% |
| parasite | 352 | 1.1% |
| virus | 120 | 0.4% |

---

## 五、字段映射与数据清洗

### 5.1 临床数据字段映射

| 原始中文表头 | 标准英文字段名 | 说明 |
|-------------|---------------|------|
| 标本号 | **Sample** | 样本唯一编号 |
| 患者ID | **HospitalizationNo** | 患者住院号 |
| 性别 | **Gender** | 男/女 |
| 年龄 | **Age** | 原始格式保留（如"37岁"） |
| 标本采集时间 | **SampleDate** | 采集日期时间 |
| 标本接收时间 | **ReceiveTime** | 接收日期时间 |
| 送检科室 | **Department** | 科室名称 |
| 标本类型 | **StypeChinese** | 脑脊液 |
| 临床诊断 | **Diagnose** | 主要诊断 |
| 主诉及重要信息 | **Symptom** | 临床症状 |
| 既往史 | **Atype** | 既往病史 |
| - | **Hospital** | 固定值：PUMCH |

### 5.2 数据质量检查结果

| 检查项 | 结果 |
|-------|------|
| **缺失值** | 既往史 1 条缺失（标本号20250413CER234），其余字段完整 |
| **年龄格式** | 1 条为"2天"（新生儿），其余为"XX岁"格式 |
| **换行符** | 8 条记录包含换行符（病历正常格式，已保留） |
| **标本号唯一性** | 50/50，无重复 |
| **标点符号** | 全角标点是中文文本的正常使用，无异常 |

**数据质量评级**: ⭐⭐⭐⭐⭐ 优秀

---

## 六、mNGS解读模板对比分析

### 6.1 三个模板概况

| 模板 | 字段数 | 特有字段 | 状态 |
|-----|-------|---------|------|
| **CSF(脑脊液)** | 173 | 28个 | 多级表头 |
| **下呼(下呼吸道)** | 153 | 1个 | 单级表头 |
| **血液** | 159 | 18个 | 单级表头 |
| **共有字段** | 134 | - | - |

### 6.2 发现的问题

#### 问题1：字段命名不统一（需改进）
| 含义 | CSF模板 | 下呼/血液模板 | 建议统一 |
|-----|--------|--------------|---------|
| 申请医生 | 送检医生 | 申请医生 | **申请医生** |
| 报告解读人 | 解读人 | 报告解读人 | **报告解读人** |
| 回溯时间 | 回溯日期 | 病例回溯时间/回溯时间 | **回溯时间** |
| 血细胞因子时间 | 细胞因子检测时间 | 血细胞因子检测时间 | **血细胞因子检测时间** |
| GM时间 | 血GM时间 | GM时间 | **血GM时间** |

#### 问题2：表头结构不一致
- CSF模板：多级表头（第一行分类，第二行字段名）
- 下呼/血液模板：单级表头
- **建议**：统一为单级表头

#### 问题3：字段与标本类型不匹配
| 字段 | CSF | 下呼 | 血液 | 建议 |
|-----|-----|------|-----|------|
| CSF/胸腹水常规时间 | ✓ | ✓ | ✓ | 下呼/血液应删除 |
| BAL GM时间 | ✓ | ✓ | ✗ | CSF应删除 |

### 6.3 合理的差异化设计

**CSF特有字段（神经科专科）**：
- 脑脊液常规+生化（cl、乳酸、葡萄糖、蛋白）
- 脑脊液脱落细胞学
- 自免脑抗体（NMDA-R-Ab、CASPR2-Ab等）
- CSF细胞因子（IL-6、IL-8、IL-10、TNF）

**血液特有字段（脓毒症/重症评估）**：
- qSOFA评分相关：呼吸频率、收缩压、GCS评分
- 器官功能：氧合指数、胆红素、肌酐、尿量
- 血流动力学：体温、心率、血管活性药物
- 感染标志物：SAA、血培养报阳时间

**下呼模板缺失字段**：
- BALF细胞分类计数（淋巴细胞、中性粒细胞、巨噬细胞等）
- BALF GM实验

---

## 七、mNGS报告字段详解

### 7.1 基础信息字段（1-6）

| 序号 | 字段名 | 中文含义 | 说明 |
|-----|-------|---------|------|
| 1 | **#Sample** | 样本编号 | 如：20250408CER160S7-1-T160D |
| 2 | **Type** | 病原体类型 | bacteria/virus/fungi/parasite |
| 3 | **Species** | 物种拉丁名 | 如：Staphylococcus_hominis |
| 4 | **Chinese** | 物种中文名 | 如：人葡萄球菌 |
| 5 | **Genus** | 属拉丁名 | 如：Staphylococcus |
| 6 | **GenusChinese** | 属中文名 | 如：葡萄球菌属 |

### 7.2 丰度相关字段（7-8, 23-24）

| 序号 | 字段名 | 中文含义 |
|-----|-------|---------|
| 7 | **Re_Abu** | 种相对丰度 |
| 8 | **Re_Abu_Genus** | 属相对丰度 |
| 23 | **abs_Abu** | 种绝对丰度 |
| 24 | **abs_Abu_Genus** | 属绝对丰度 |

### 7.3 比对序列数字段（10-17）

| 序号 | 字段名 | 中文含义 |
|-----|-------|---------|
| 14 | **AAR** | 种所有比对序列数 |
| 15 | **SAR** | 种特异比对序列数（关键指标）|
| 16 | **AARG** | 属比对序列数 |
| 17 | **SARG** | 属特异比对序列数 |
| 10 | **SDAAR** | 种标准化所有比对序列数 |
| 11 | **SDSAR** | 种标准化特异比对序列数 |

### 7.4 覆盖度与深度字段（18-22）

| 序号 | 字段名 | 中文含义 |
|-----|-------|---------|
| 18 | **Coverage** | 覆盖度 |
| 19 | **Cov_rate** | 覆盖百分比 |
| 20 | **Depth** | 深度 |
| 21 | **PredictDepth** | 预测深度 |
| 22 | **Depth_rate** | 深度比率 |

### 7.5 统计指数字段（27-31）【推测】

| 序号 | 字段名 | 中文含义 | 示例 | 说明 |
|-----|-------|---------|------|------|
| 27 | **Specific_index** | 特异性指数 | 0.99 | 物种特异性评分，0-1之间 |
| 28 | **Reads_index** | Reads覆盖指数 | 1.0 | 基因组覆盖完整度指标 |
| 29 | **Depth_index** | 深度均匀性指数 | 0.9176 | 测序深度分布均匀性 |
| 30 | **Dispersion_index** | 离散均匀性指数 | 1.0 | 序列分布均匀性评分 |
| 31 | **Dispersion_CV** | 覆盖度变异系数 | 0.21 | CV值，衡量覆盖波动 |

### 7.6 BAR系列字段（32-35）【推测】

基于数值分析（BAR介于SAR和AAR之间），推测BAR为"高质量比对序列"。

| 序号 | 字段名 | 中文含义 | 示例 |
|-----|-------|---------|------|
| 32 | **BAR** | 高质量比对序列数 | 3054.0 |
| 33 | **BARG** | 属高质量比对序列数 | 3735.0 |
| 34 | **SDBAR** | 标准化高质量比对序列数 | 4021.0 |
| 35 | **SDBARG** | 属标准化高质量比对序列数 | 4918.0 |

### 7.7 Identity/Similarity系列（36-41）【推测】

| 序号 | 字段名 | 中文含义 |
|-----|-------|---------|
| 36 | **AAR_identity** | 全序列一致性 |
| 37 | **BAR_identity** | 高质量序列一致性 |
| 38 | **SAR_identity** | 特异序列一致性 |
| 39 | **AAR_similarity** | 全序列相似度 |
| 40 | **BAR_similarity** | 高质量序列相似度 |
| 41 | **SAR_similarity** | 特异序列相似度 |

### 7.8 Read长度字段（42-44）【推测】

| 序号 | 字段名 | 中文含义 | 示例 |
|-----|-------|---------|------|
| 42 | **AAR_len** | 全序列平均长度(bp) | 62.6 |
| 43 | **BAR_len** | 高质量序列平均长度(bp) | 61.6 |
| 44 | **SAR_len** | 特异序列平均长度(bp) | 62.8 |

### 7.9 Abu_reads系列（45-47）【推测】

| 序号 | 字段名 | 中文含义 | 示例 |
|-----|-------|---------|------|
| 45 | **Abu_reads** | 种水平reads丰度 | 2235.0 |
| 46 | **Abu_reads_genus** | 属水平reads丰度 | 3733.0 |
| 47 | **Abu_reads_kingdom** | 界水平reads丰度 | 8904.0 |

---

## 八、数据导入过程

### 8.1 导入步骤

1. **连接数据库** - 使用 psycopg2 连接 PMAID-PUMCH
2. **创建表结构** - 按标准设计创建 sample 和 pathogen 表
3. **读取数据** - 使用 pandas 读取 Excel/TSV 文件
4. **字段映射** - 将原始字段映射为标准字段名
5. **数据清洗** - 处理空值、格式转换
6. **批量插入** - 使用 `execute_values` 批量导入
7. **数据验证** - 核对记录数、样本数、类型分布

### 8.2 关键代码

```python
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

# 连接数据库
conn = psycopg2.connect(**config)
cursor = conn.cursor()

# 读取临床数据
df = pd.read_excel('CSF-50例-to华大.xls')

# 字段映射
field_mapping = {
    '标本号': 'Sample',
    '患者ID': 'HospitalizationNo',
    '年龄': 'Age',
    '性别': 'Gender',
    # ... 其他字段
}

# 批量插入
execute_values(cursor, insert_sql, values, page_size=1000)

# 读取mNGS报告
for filename in files:
    df = pd.read_csv(filename, sep='\t')
    execute_values(cursor, insert_sql, values)
```

---

## 九、数据统计汇总

### 9.1 样本基本信息

| 统计项 | 数值 |
|-------|------|
| 总样本数 | 50 例（临床）/ 44 例（mNGS） |
| 样本类型 | 脑脊液（100%） |
| 性别分布 | 男 29 例（58%），女 21 例（42%） |
| 年龄范围 | 2 天 - 79 岁 |
| 平均年龄 | 45.2 岁 |
| 送检科室数 | 10 个 |

### 9.2 送检科室分布（Top 5）

| 科室 | 样本数 |
|-----|-------|
| 急诊神经科 | 17 |
| 急诊内科 | 14 |
| 感染内科病房 | 6 |
| 神经内科二病房 | 5 |
| 神经内科一病房 | 2 |

### 9.3 临床诊断分布（Top 5）

| 诊断 | 样本数 |
|-----|-------|
| 发热 | 9 |
| 意识障碍 | 4 |
| 头痛 | 3 |
| 海绵窦综合征 | 2 |
| 中枢神经系统感染 | 2 |

---

## 十、改进建议

### 10.1 模板标准化建议

1. **统一字段命名规范**
   - 送检医生 → 申请医生
   - 解读人 → 报告解读人
   - 回溯日期 → 回溯时间

2. **统一表头结构**
   - 推荐：所有模板使用单级表头
   - 分类信息可作为字段前缀

3. **清理不适用字段**
   - CSF模板删除 BAL GM时间
   - 下呼/血液模板删除 CSF生化相关字段

4. **补充缺失字段**
   - 下呼模板增加 BALF细胞分类
   - 下呼模板增加 BALF GM实验

### 10.2 数据库扩展建议

可考虑创建以下关联表：
- `lab_result` - 实验室检测结果表（PCR、生化指标等）
- `imaging` - 影像学检查结果表
- `drug_treatment` - 抗感染治疗记录表
- `follow_up` - 随访和预后表

---

## 十一、附录

### 11.1 依赖环境

```
Python 3.10+
psycopg2-binary 2.9.11
pandas 2.0+
xlrd 2.0.1
```

### 11.2 相关文件清单

| 文件 | 说明 |
|-----|------|
| `CSF-50例-to华大.xls` | 原始临床数据（50例，176列） |
| `数据导出20260325final/*.anno` | mNGS检测报告（44个文件） |
| `template/CSF-解读模版.xls` | CSF解读模板（173列） |
| `template/下呼-解读模版.xlsx` | 下呼解读模板（153列） |
| `template/血液流程-解读模板.xlsx` | 血液解读模板（159列） |
| `template/表头注释版.all.xlsx` | mNGS报告字段模板（47列） |
| `.env` | 数据库连接配置 |
| `DATA_IMPORT_GUIDE.md` | 本文档 |

### 11.3 数据库验证查询

```sql
-- 统计样本数
SELECT COUNT(*) FROM sample;
-- 结果: 50

-- 统计病原体记录数
SELECT COUNT(*) FROM pathogen;
-- 结果: 30898

-- 查看样本-病原体关联
SELECT s.Sample, s.Diagnose, COUNT(p.id) as pathogen_count
FROM sample s
LEFT JOIN pathogen p ON s.Sample = p.sample
GROUP BY s.Sample, s.Diagnose;

-- 查看高置信度病原体
SELECT sample, species, chinese, sar, identity, confidence
FROM pathogen
WHERE confidence > 95 AND sar > 100
ORDER BY confidence DESC;
```

---

**文档版本**: 2.0  
**创建日期**: 2026-03-25  
**最后更新**: 2026-03-25  
**作者**: AI Assistant

---

## 工作记录

### 已完成工作清单

- [x] 连接 PMAID-PUMCH 数据库
- [x] 创建 sample 表（与 pmaid.sample 结构对齐）
- [x] 导入 50 例临床数据到 sample 表
- [x] 数据质量检查（缺失值、格式、标点）
- [x] 对比分析三个 mNGS 解读模板（CSF/下呼/血液）
- [x] 梳理 mNGS 报告 47 个字段含义
- [x] 创建 pathogen 表（47个字段）
- [x] 导入 44 个 mNGS 报告文件（30,898条记录）
- [x] 数据验证和统计
- [x] 整理完整项目文档
