# All Results With References

这份文档把当前已经讨论过的实验结果统一整理到一处，并给出可点击的模型目录、结果文件和训练日志引用。

口径说明：

- 除非单独说明，表中的主指标默认指 `Label -> Flag, 背景 -> 无害` 这套 benchmark 口径。
- `renjiTestLinchuangMianyi.jsonl.gz` 是带 `初步判断` 的原始测试集。
- `renjiTestLinchuangMianyi_nohint.jsonl.gz` 是移除 `初步判断` 后的公平测试集。
- `无害召回-病例` 在当前多数全量 `renjiTest` benchmark 下分母为 `0`，因此通常没有可比性，这里仍保留原值。

## 1. Qwen3-8B Pretrain 系列

### 1.1 直接加载 pretrain adapter 的基线

这条线是不做 `renjiTrain` SFT，只加载 continued-pretraining adapter 直接评测。

| Variant | Split | 病原准确率 | 有害召回 | 无害召回 | 病例有害全召回比例 | Model | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| direct pretrain adapter baseline | `balanced500` | `0.9120` | `0.8240` | `1.0000` | `0.8267` | [`qwen3_8b_pretrain/global_step39000`](../model/adapters/qwen3_8b_pretrain/global_step39000) | 历史汇总见 [`RESULTS_SUMMARY.md`](./RESULTS_SUMMARY.md) |
| direct pretrain adapter baseline | `renjiTest full` | `0.9916` | `0.8250` | `0.9932` | `0.8081` | [`qwen3_8b_pretrain/global_step39000`](../model/adapters/qwen3_8b_pretrain/global_step39000) | 历史汇总见 [`RESULTS_SUMMARY.md`](./RESULTS_SUMMARY.md) 和 [`label_flag_audit/REPORT.md`](../analysis/label_flag_audit/REPORT.md) |

说明：

- 这条线的原始 `infer/output` 结果文件当前未保留在仓库中，现有可引用结果来自历史汇总文档。

### 1.2 pretrain + 原始分布 SFT

这条线是你最早跑的版本：在 `qwen3_8b_pretrain` 基础上，直接用原始 `renjiTrain` 分布继续 SFT，不做 `harmful10pct`。

| Variant | Split | Checkpoint | 病原准确率 | 有害召回 | 无害召回 | 病例准确率 | 病例有害召回 | 病例无害召回 | 病例有害全召回比例 | Model | Result |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| original train distribution | `dev500` | `ckpt2391` | `0.9020` | `0.8040` | `1.0000` | `0.9485` | `0.9451` | `1.0000` | `0.6484` | [`qwen3_8b_pretrain_renji_label_swift/checkpoint-2391`](../model/adapters/qwen3_8b_pretrain_renji_label_swift/checkpoint-2391) | [`qwen3_8b_ckpt2391_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_ckpt2391_dev500_choicescore_eval_benchmark.json) |
| original train distribution | `renjiTest full` | `ckpt2391` | `0.9966` | `0.8121` | `0.9982` | `0.9456` | `0.9456` | `0.0000` | `0.6771` | [`qwen3_8b_pretrain_renji_label_swift/checkpoint-2391`](../model/adapters/qwen3_8b_pretrain_renji_label_swift/checkpoint-2391) | [`qwen3_8b_ckpt2391_renji_test_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_ckpt2391_renji_test_choicescore_eval_benchmark.json) |

补充引用：

- 训练配置：[`qwen3_8b_pretrain_renji_swift_14card.env`](../train/config/qwen3_8b_pretrain_renji_swift_14card.env)
- 训练日志：[`qwen3_8b_pretrain_14card_133402.log`](../train/logs/qwen3_8b_pretrain_14card_133402.log)

### 1.3 pretrain + 原始分布 SFT + bias 调整

这条线不是重训练，而是在 `ckpt2391` 推理阶段额外加了 harmful bias，仅作辅助分析，不是正式主结果。

| Variant | Split | 病原准确率 | 有害召回 | 无害召回 | 病例有害全召回比例 | Model | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| original SFT + `bias077` | `dev500` | `0.9920` | `0.9840` | `1.0000` | `0.9560` | [`qwen3_8b_pretrain_renji_label_swift/checkpoint-2391`](../model/adapters/qwen3_8b_pretrain_renji_label_swift/checkpoint-2391) | [`qwen3_8b_ckpt2391_dev500_bias077_eval_benchmark.json`](../infer/output/qwen3_8b_ckpt2391_dev500_bias077_eval_benchmark.json) |

补充引用：

- bias 搜索记录：[`qwen3_8b_ckpt2391_dev500_bias_tuning.json`](../infer/output/qwen3_8b_ckpt2391_dev500_bias_tuning.json)
- `renjiTest` 这条线当前只保留了 partial snapshot，不作为正式对外结果：
  [`qwen3_8b_ckpt2391_renji_test_bias077_partial_snapshot_benchmark.json`](../infer/output/qwen3_8b_ckpt2391_renji_test_bias077_partial_snapshot_benchmark.json)

### 1.4 pretrain + harmful10pct 带提示版

这条线训练和测试都保留了 `初步判断`，因此全量 `renjiTest` 结果不能当公平盲测。

| Variant | Split | Checkpoint | 病原准确率 | 有害召回 | 无害召回 | 病例准确率 | 病例有害召回 | 病例无害召回 | 病例有害全召回比例 | Model | Result |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| harmful10pct with hint | `dev500` | `ckpt400` | `0.9340` | `0.8680` | `1.0000` | `0.9588` | `0.9560` | `1.0000` | `0.6923` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-400`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-400) | [`qwen3_8b_harmful10pct_ckpt400_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_harmful10pct_ckpt400_dev500_choicescore_eval_benchmark.json) |
| harmful10pct with hint | `dev500` | `ckpt500` | `0.9540` | `0.9080` | `1.0000` | `0.9691` | `0.9670` | `1.0000` | `0.7692` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-500`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-500) | [`qwen3_8b_harmful10pct_ckpt500_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_harmful10pct_ckpt500_dev500_choicescore_eval_benchmark.json) |
| harmful10pct with hint | `dev500` | `ckpt600` | `0.9360` | `0.8720` | `1.0000` | `0.9588` | `0.9560` | `1.0000` | `0.6813` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-600`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-600) | [`qwen3_8b_harmful10pct_ckpt600_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_harmful10pct_ckpt600_dev500_choicescore_eval_benchmark.json) |
| harmful10pct with hint | `dev500` | `ckpt700` | `0.9460` | `0.8920` | `1.0000` | `0.9588` | `0.9560` | `1.0000` | `0.7363` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-700`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-700) | [`qwen3_8b_harmful10pct_ckpt700_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_harmful10pct_ckpt700_dev500_choicescore_eval_benchmark.json) |
| harmful10pct with hint | `dev500` | `ckpt800` | `0.9460` | `0.8920` | `1.0000` | `0.9588` | `0.9560` | `1.0000` | `0.7363` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-800`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-800) | [`qwen3_8b_harmful10pct_ckpt800_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_harmful10pct_ckpt800_dev500_choicescore_eval_benchmark.json) |
| harmful10pct with hint | `dev500` | `ckpt896` | `0.9460` | `0.8920` | `1.0000` | `0.9588` | `0.9560` | `1.0000` | `0.7363` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-896`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-896) | [`qwen3_8b_harmful10pct_ckpt896_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_harmful10pct_ckpt896_dev500_choicescore_eval_benchmark.json) |
| harmful10pct with hint | `renjiTest full` | `ckpt500` | `0.9952` | `0.9334` | `0.9958` | `0.9769` | `0.9769` | `0.0000` | `0.8353` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-500`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_8card/checkpoint-500) | [`qwen3_8b_harmful10pct_ckpt500_renji_test_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_harmful10pct_ckpt500_renji_test_choicescore_eval_benchmark.json) |

### 1.5 pretrain + harmful10pct nohint 公平版

这条线是当前 `Qwen3-8B pretrain` 路线里最可信、最推荐汇报的版本。

| Variant | Split | Checkpoint | 病原准确率 | 有害召回 | 无害召回 | 病例准确率 | 病例有害召回 | 病例无害召回 | 病例有害全召回比例 | Model | Result |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| harmful10pct nohint | `dev500` | `ckpt700` | `0.9440` | `0.8880` | `1.0000` | `0.9381` | `0.9341` | `1.0000` | `0.7143` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-700`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-700) | [`qwen3_8b_nohint_checkpoint-700_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_nohint_checkpoint-700_dev500_choicescore_eval_benchmark.json) |
| harmful10pct nohint | `dev500` | `ckpt800` | `0.9580` | `0.9160` | `1.0000` | `0.9691` | `0.9670` | `1.0000` | `0.7912` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-800`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-800) | [`qwen3_8b_nohint_checkpoint-800_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_nohint_checkpoint-800_dev500_choicescore_eval_benchmark.json) |
| harmful10pct nohint | `dev500` | `ckpt900` | `0.9620` | `0.9240` | `1.0000` | `0.9691` | `0.9670` | `1.0000` | `0.8132` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-900`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-900) | [`qwen3_8b_nohint_checkpoint-900_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_nohint_checkpoint-900_dev500_choicescore_eval_benchmark.json) |
| harmful10pct nohint | `dev500` | `ckpt1000` | `0.9560` | `0.9120` | `1.0000` | `0.9691` | `0.9670` | `1.0000` | `0.7802` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-1000`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-1000) | [`qwen3_8b_nohint_checkpoint-1000_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_nohint_checkpoint-1000_dev500_choicescore_eval_benchmark.json) |
| harmful10pct nohint | `dev500` | `ckpt1100` | `0.9540` | `0.9080` | `1.0000` | `0.9588` | `0.9560` | `1.0000` | `0.7692` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-1100`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-1100) | [`qwen3_8b_nohint_checkpoint-1100_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_nohint_checkpoint-1100_dev500_choicescore_eval_benchmark.json) |
| harmful10pct nohint | `dev500` | `ckpt1194` | `0.9580` | `0.9160` | `1.0000` | `0.9691` | `0.9670` | `1.0000` | `0.7912` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-1194`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-1194) | [`qwen3_8b_nohint_checkpoint-1194_dev500_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_nohint_checkpoint-1194_dev500_choicescore_eval_benchmark.json) |
| harmful10pct nohint | `renjiTest full` | `ckpt900` | `0.9906` | `0.9396` | `0.9910` | `0.9967` | `0.9967` | `0.0000` | `0.8501` | [`qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-900`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-900) | [`qwen3_8b_nohint_checkpoint-900_renji_test_choicescore_eval_benchmark.json`](../infer/output/qwen3_8b_nohint_checkpoint-900_renji_test_choicescore_eval_benchmark.json) |

补充引用：

- 训练日志：[`qwen3_8b_harmful10pct_nohint_train_6card_232239.log`](../train/logs/qwen3_8b_harmful10pct_nohint_train_6card_232239.log)

## 2. Qwen3.5-9B 系列

### 2.1 原始主线历史结果

这条线是最早的 `Qwen3.5-9B renjiTrain` 主线。当前仓库里模型 checkpoint 还在，但早期 `balanced500` 和 partial `renjiTest` 的原始 `infer/output` 文件已经不在当前目录中，因此这里只能引用历史汇总。

| Variant | Split | 病原准确率 | 有害召回 | 无害召回 | 病例有害全召回比例 | Model | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| original main line | `balanced500 ckpt1200` | `0.9580` | `0.9160` | `1.0000` | `0.8960` | [`qwen35_9b_renji_label`](../model/adapters/qwen35_9b_renji_label) | 历史汇总见 [`RESULTS_SUMMARY.md`](./RESULTS_SUMMARY.md) |
| original main line | `balanced500 ckpt1400` | `0.9580` | `0.9160` | `1.0000` | `0.9010` | [`qwen35_9b_renji_label`](../model/adapters/qwen35_9b_renji_label) | 历史汇总见 [`RESULTS_SUMMARY.md`](./RESULTS_SUMMARY.md) |
| original main line | `balanced500 ckpt2391` | `0.9520` | `0.9040` | `1.0000` | `0.8861` | [`qwen35_9b_renji_label/checkpoint-2391`](../model/adapters/qwen35_9b_renji_label/checkpoint-2391) | 历史汇总见 [`RESULTS_SUMMARY.md`](./RESULTS_SUMMARY.md) |
| original main line | `renjiTest partial ckpt1600` | `0.9968` | `0.9185` | `0.9976` | `0.9098` | [`qwen35_9b_renji_label`](../model/adapters/qwen35_9b_renji_label) | 历史汇总见 [`RESULTS_SUMMARY.md`](./RESULTS_SUMMARY.md) |
| original main line | `renjiTest partial ckpt2391` | `0.9970` | `0.9630` | `0.9973` | `0.9615` | [`qwen35_9b_renji_label/checkpoint-2391`](../model/adapters/qwen35_9b_renji_label/checkpoint-2391) | 历史汇总见 [`RESULTS_SUMMARY.md`](./RESULTS_SUMMARY.md) |

### 2.2 harmful10pct nohint 14 卡版

| Variant | Split | 病原准确率 | 有害召回 | 无害召回 | 病例准确率 | 病例有害召回 | 病例无害召回 | 病例有害全召回比例 | Model | Result |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| harmful10pct nohint 14-card | `renjiTest full nohint` | `0.9895` | `0.8471` | `0.9908` | `0.9901` | `0.9901` | `0.0000` | `0.7068` | [`qwen35_9b_renji_label_harmful10pct_nohint_14card`](../model/adapters/qwen35_9b_renji_label_harmful10pct_nohint_14card) | [`qwen35_h10_nohint_final_renji_test_nohint_choicescore_eval_benchmark.json`](../infer/output/qwen35_h10_nohint_final_renji_test_nohint_choicescore_eval_benchmark.json) |

补充引用：

- 训练日志：[`qwen35_9b_harmful10pct_nohint_14card_072046.log`](../train/logs/qwen35_9b_harmful10pct_nohint_14card_072046.log)

### 2.3 harmful10pct nohint 16 卡 8B-style 版

| Variant | Split | Checkpoint | 病原准确率 | 有害召回 | 无害召回 | 病例准确率 | 病例有害召回 | 病例无害召回 | 病例有害全召回比例 | Model | Result |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| harmful10pct nohint 16c 8B-style | `dev500 nohint` | `ckpt100` | `0.7740` | `0.5720` | `0.9760` | `0.8660` | `0.8571` | `1.0000` | `0.3516` | [`qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle/checkpoint-100`](../model/adapters/qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle/checkpoint-100) | [`qwen35_9b_8bstyle_ckpt100_dev500_nohint_choicescore_eval_benchmark.json`](../infer/output/qwen35_9b_8bstyle_ckpt100_dev500_nohint_choicescore_eval_benchmark.json) |
| harmful10pct nohint 16c 8B-style | `dev500 nohint` | `ckpt300` | `0.9320` | `0.8680` | `0.9960` | `0.9794` | `0.9780` | `1.0000` | `0.7912` | [`qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle/checkpoint-300`](../model/adapters/qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle/checkpoint-300) | [`qwen35_9b_8bstyle_ckpt300_dev500_nohint_choicescore_eval_benchmark.json`](../infer/output/qwen35_9b_8bstyle_ckpt300_dev500_nohint_choicescore_eval_benchmark.json) |
| harmful10pct nohint 16c 8B-style | `dev500 nohint` | `ckpt400` | `0.9340` | `0.8720` | `0.9960` | `0.9691` | `0.9670` | `1.0000` | `0.8022` | [`qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle/checkpoint-400`](../model/adapters/qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle/checkpoint-400) | [`qwen35_9b_8bstyle_ckpt400_dev500_nohint_choicescore_eval_benchmark.json`](../infer/output/qwen35_9b_8bstyle_ckpt400_dev500_nohint_choicescore_eval_benchmark.json) |
| harmful10pct nohint 16c 8B-style | `dev500 nohint` | `ckpt448` | `0.9340` | `0.8720` | `0.9960` | `0.9691` | `0.9670` | `1.0000` | `0.8022` | [`qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle/checkpoint-448`](../model/adapters/qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle/checkpoint-448) | [`qwen35_9b_8bstyle_ckpt448_dev500_nohint_choicescore_eval_benchmark.json`](../infer/output/qwen35_9b_8bstyle_ckpt448_dev500_nohint_choicescore_eval_benchmark.json) |
| harmful10pct nohint 16c 8B-style | `renjiTest full nohint` | `ckpt400` | `0.9877` | `0.8561` | `0.9888` | `0.9901` | `0.9901` | `0.0000` | `0.7348` | [`qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle/checkpoint-400`](../model/adapters/qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle/checkpoint-400) | [`qwen35_9b_8bstyle_ckpt400_renji_test_nohint_choicescore_eval_benchmark.json`](../infer/output/qwen35_9b_8bstyle_ckpt400_renji_test_nohint_choicescore_eval_benchmark.json) |

补充引用：

- 训练日志：[`qwen35_9b_h10_nohint_16c_8bstyle_0324.log`](../train/logs/qwen35_9b_h10_nohint_16c_8bstyle_0324.log)
- 全量评测日志：[`qwen35_9b_8bstyle_ckpt400_renji_test_nohint_eval_16c_0324.log`](../train/logs/qwen35_9b_8bstyle_ckpt400_renji_test_nohint_eval_16c_0324.log)

### 2.4 原始分布 nohint 16 卡 8B-style 版

这条线当前仍在训练中，还没有正式 `dev500` / `renjiTest` 结果。

| Variant | Status | Model | Log |
| --- | --- | --- | --- |
| original distribution nohint 16c 8B-style | running, latest saved checkpoints: `200/400/600/800/1000` | [`qwen35_9b_renji_label_nohint_16card_8bstyle`](../model/adapters/qwen35_9b_renji_label_nohint_16card_8bstyle) | [`qwen35_9b_nohint_full_16c_8bstyle_0324.log`](../train/logs/qwen35_9b_nohint_full_16c_8bstyle_0324.log) |

当前日志末尾状态：

- latest loss line: `{'loss': '0.00518', 'grad_norm': '0.02803', 'learning_rate': '2.202e-05', 'epoch': '0.7631'}`

## 3. 当前建议默认汇报口径

如果只看正式、当前可直接对外引用的结果：

| Model Line | Recommended Result | 病原准确率 | 有害召回 | 无害召回 | 病例有害全召回比例 | Model | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| `Qwen3-8B pretrain` | harmful10pct nohint `ckpt900` | `0.9906` | `0.9396` | `0.9910` | `0.8501` | [`checkpoint-900`](../model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card/checkpoint-900) | [`benchmark`](../infer/output/qwen3_8b_nohint_checkpoint-900_renji_test_choicescore_eval_benchmark.json) |
| `Qwen3.5-9B` | harmful10pct nohint 16c 8B-style `ckpt400` | `0.9877` | `0.8561` | `0.9888` | `0.7348` | [`checkpoint-400`](../model/adapters/qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle/checkpoint-400) | [`benchmark`](../infer/output/qwen35_9b_8bstyle_ckpt400_renji_test_nohint_choicescore_eval_benchmark.json) |

## 4. 备注

- `Qwen3-8B pretrain + 原始分布 SFT` 的 `ckpt2391` 是你第一版正式训练版，不是“只加载 pretrain adapter 直接测”的基线。
- `Qwen3-8B harmful10pct 带提示版` 的全量 `renjiTest` 结果虽然数值高，但不是公平盲测。
- `Qwen3-8B harmful10pct nohint ckpt900` 目前仍是这批实验里最强的公平结果。
- `Qwen3.5-9B` 当前最强的公平落地结果，是 `harmful10pct nohint 16c 8B-style ckpt400`。
