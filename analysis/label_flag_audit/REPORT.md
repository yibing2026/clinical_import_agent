# Label / Flag Audit

这份目录专门记录 `Label` 与 `Flag` 的定义、冲突、复现脚本，以及当前预测结果在两套金标下的统计。

## 目录

- `scripts/label_flag_stats.py`
- `scripts/relabel_predictions_from_dataset.py`
- `scripts/benchmark_case_pathogen_metrics.py`
- `outputs/label_flag_dataset_stats.json`
- `outputs/qwen3_8b_pretrain_predictions_label.jsonl.gz`
- `outputs/qwen3_8b_pretrain_predictions_flag.jsonl.gz`
- `outputs/qwen35_9b_partial_predictions_label.jsonl.gz`
- `outputs/qwen35_9b_partial_predictions_flag.jsonl.gz`
- `outputs/qwen3_8b_pretrain_benchmark_label.json`
- `outputs/qwen3_8b_pretrain_benchmark_flag.json`
- `outputs/qwen35_9b_partial_benchmark_label.json`
- `outputs/qwen35_9b_partial_benchmark_flag.json`

## Label / Flag 在数据生成里的含义

来源代码：

- `infer/dataSetAll.py`
- `infer/testSet.py`

当前数据构造方式是两阶段：

1. 先根据“检出可信度 + 是否背景病原”做一次初步判断，这一步写入 `Flag`，标签空间是：
   - `有害`
   - `无害`
   - `背景`
2. 再结合患者临床表型、免疫状态、病原致病信息做最终判断，这一步写入 `Label`，标签空间是：
   - `有害`
   - `无害`

所以：

- `Flag` 是三分类，显式保留 `背景`
- `Label` 是二分类，不保留 `背景`
- 两者不是同义字段

## 统计命令

训练集与测试集分布：

```bash
uv run python analysis/label_flag_audit/scripts/label_flag_stats.py \
  infer/renjiTrainLinchuangMianyi.jsonl.gz \
  /mnt3/mltest/PMAID/PMAID/infer/renjiTestLinchuangMianyi.jsonl.gz \
  --output analysis/label_flag_audit/outputs/label_flag_dataset_stats.json
```

把已有预测结果按 `Label` 重挂金标：

```bash
uv run python analysis/label_flag_audit/scripts/relabel_predictions_from_dataset.py \
  --predictions infer/output/qwen3_8b_pretrain_renji_test_parallel_predictions.jsonl \
  --dataset /mnt3/mltest/PMAID/PMAID/infer/renjiTestLinchuangMianyi.jsonl.gz \
  --output analysis/label_flag_audit/outputs/qwen3_8b_pretrain_predictions_label.jsonl \
  --gold-fields Label
```

把已有预测结果按 `Flag + 背景->无害` 重挂金标：

```bash
uv run python analysis/label_flag_audit/scripts/relabel_predictions_from_dataset.py \
  --predictions infer/output/qwen3_8b_pretrain_renji_test_parallel_predictions.jsonl \
  --dataset /mnt3/mltest/PMAID/PMAID/infer/renjiTestLinchuangMianyi.jsonl.gz \
  --output analysis/label_flag_audit/outputs/qwen3_8b_pretrain_predictions_flag.jsonl \
  --gold-fields Flag,Label \
  --normalize-background
```

对重挂后的预测跑 benchmark：

```bash
uv run python analysis/label_flag_audit/scripts/benchmark_case_pathogen_metrics.py \
  --predictions analysis/label_flag_audit/outputs/qwen3_8b_pretrain_predictions_flag.jsonl \
  --output analysis/label_flag_audit/outputs/qwen3_8b_pretrain_benchmark_flag.json
```

如果要把大预测文件压缩后再交给 DVC：

```bash
gzip -f analysis/label_flag_audit/outputs/*.jsonl
env XDG_STATE_HOME=/tmp/xdg-state XDG_CACHE_HOME=/tmp/xdg-cache \
  dvc add analysis/label_flag_audit/outputs/*.jsonl.gz
```

## 数据集分布

### 训练集

文件：`infer/renjiTrainLinchuangMianyi.jsonl.gz`

总条数：`267744`

`Label` 分布：

- `无害`: `264561`，`98.8112%`
- `有害`: `3183`，`1.1888%`

`Flag` 分布：

- `无害`: `256878`，`95.9416%`
- `背景`: `6671`，`2.4916%`
- `有害`: `4195`，`1.5668%`

`Label != Flag`：

- `8765`，`3.2736%`

高频组合与关键冲突：

- `Label=无害, Flag=背景`: `6525`
- `Label=有害, Flag=有害`: `2569`
- `Label=无害, Flag=有害`: `1626`
- `Label=有害, Flag=无害`: `468`
- `Label=有害, Flag=背景`: `146`

### 测试集

文件：`/mnt3/mltest/PMAID/PMAID/infer/renjiTestLinchuangMianyi.jsonl.gz`

总条数：`199210`

`Label` 分布：

- `无害`: `197438`，`99.1105%`
- `有害`: `1772`，`0.8895%`

`Flag` 分布：

- `无害`: `192577`，`96.6703%`
- `背景`: `4013`，`2.0145%`
- `有害`: `2620`，`1.3152%`

`Label != Flag`：

- `5368`，`2.6946%`

高频组合与关键冲突：

- `Label=无害, Flag=背景`: `3954`
- `Label=有害, Flag=有害`: `1489`
- `Label=无害, Flag=有害`: `1131`
- `Label=有害, Flag=无害`: `224`
- `Label=有害, Flag=背景`: `59`

## 当前预测结果双口径统计

这里统计的是当前已经存在的两份预测：

- `Qwen3-8B pretrain`：全量 `renjiTest`
- `Qwen3.5-9B`：当前较完整的 partial 结果 `190961` 条

`Qwen3.5-9B full_live` 仍在运行中，不纳入这份固定报告。

### Qwen3-8B pretrain

原始预测：

- `infer/output/qwen3_8b_pretrain_renji_test_parallel_predictions.jsonl`

| Gold 标准 | 病原准确率 | 有害召回-病原 | 无害召回-病原 | 病例准确率 | 有害召回-病例 | 无害召回-病例 | 有害全部召回病例比例 | 备注 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `Label` | `0.991220` | `0.809819` | `0.992848` | `0.965404` | `0.965404` | `0.000000` | `0.668863` | `case_gold_harmless = 0` |
| `Flag + 背景->无害` | `0.991260` | `0.711069` | `0.994995` | `0.967051` | `0.982935` | `0.523810` | `0.341297` | `case_gold_harmless = 21` |

对应输出：

- `outputs/qwen3_8b_pretrain_predictions_label.jsonl.gz`
- `outputs/qwen3_8b_pretrain_predictions_flag.jsonl.gz`
- `outputs/qwen3_8b_pretrain_benchmark_label.json`
- `outputs/qwen3_8b_pretrain_benchmark_flag.json`

### Qwen3.5-9B partial

原始预测：

- `infer/output/qwen35_renji_test_parallel_partial_predictions_190961.jsonl`

| Gold 标准 | 病原准确率 | 有害召回-病原 | 无害召回-病原 | 病例准确率 | 有害召回-病例 | 无害召回-病例 | 有害全部召回病例比例 | 备注 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `Label` | `0.996549` | `0.879462` | `0.997606` | `0.952224` | `0.958264` | `0.500000` | `0.737896` | partial，仅 `190961` 条 |
| `Flag + 背景->无害` | `0.994721` | `0.688694` | `0.998801` | `0.945634` | `0.969019` | `0.423077` | `0.347676` | partial，仅 `190961` 条 |

对应输出：

- `outputs/qwen35_9b_partial_predictions_label.jsonl.gz`
- `outputs/qwen35_9b_partial_predictions_flag.jsonl.gz`
- `outputs/qwen35_9b_partial_benchmark_label.json`
- `outputs/qwen35_9b_partial_benchmark_flag.json`

## 当前结论

- `Label` 与 `Flag` 在训练集和测试集都存在稳定冲突，冲突率大约在 `2.7% ~ 3.3%`。
- 当前仓库里如果训练监督主要学的是 `Label`，那再拿 `Flag + 背景->无害` 口径去考，病原级有害召回会明显下降。
- `Label` 口径下，这份全量 `renjiTest` 的病例级无害样本为 `0`，所以 `无害召回-病例` 在这套协议下没有可比性。
- `Flag + 背景->无害` 口径下，病例级无害样本恢复为小量正数，但分母仍然很小，指标抖动会比较大。
- 当前目录下的大预测文件已经压缩为 `jsonl.gz` 并重新纳入 DVC。
