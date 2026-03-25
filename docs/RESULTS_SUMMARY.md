# Current Results

这份结果摘要只保留当前讨论里真正有决策价值的实验。

## Recommended Reporting

- 对外默认先报 `Qwen3.5-9B ckpt1200 balanced500`。
- 如果要说明训练终点，再补 `Qwen3.5-9B ckpt2391 balanced500`，并明确它不是最优 checkpoint。
- `renjiTest partial` 结果只用于观察全量 test 进度，不作为最终定稿结果。
- `Qwen3-8B renjiTrain SFT harmful10pct ckpt500 renjiTest` 这版要明确标注为“带初步判断提示版本”，不要当严格盲测结果。
- `Qwen3-8B harmful10pct nohint checkpoint-900 renjiTest` 是当前 `8B` 线上最可信的一版公平结果。

## Qwen3.5-9B

| Experiment | Samples | 准确率-病原 | 有害召回-病原 | 无害召回-病原 | 准确率-病例 | 有害召回-病例 | 无害召回-病例 | 有害全部召回病例比例 | Note |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Qwen3.5-9B ckpt1200 balanced500 | 500 | 0.9580 | 0.9160 | 1.0000 | 0.9541 | 0.9257 | 1.0000 | 0.8960 | 当前最好区间 |
| Qwen3.5-9B ckpt1400 balanced500 | 500 | 0.9580 | 0.9160 | 1.0000 | 0.9511 | 0.9208 | 1.0000 | 0.9010 | 当前最好区间 |
| Qwen3.5-9B ckpt2391 balanced500 | 500 | 0.9520 | 0.9040 | 1.0000 | 0.9450 | 0.9109 | 1.0000 | 0.8861 | 训练终点，不是最优点 |
| Qwen3.5-9B ckpt1600 renjiTest partial | 14000 | 0.9968 | 0.9185 | 0.9976 | 0.9471 | 0.9180 | 0.9545 | 0.9098 | 全量 test 进行中时的较完整部分结果 |
| Qwen3.5-9B ckpt2391 renjiTest partial | 2000 | 0.9970 | 0.9630 | 0.9973 | 0.9850 | 0.9615 | 0.9862 | 0.9615 | 终点 checkpoint 的早期部分结果 |

## Qwen3-8B Base + Pretrain Adapter

| Experiment | Samples | 准确率-病原 | 有害召回-病原 | 无害召回-病原 | 准确率-病例 | 有害召回-病例 | 无害召回-病例 | 有害全部召回病例比例 | Note |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Qwen3-8B base + pretrain adapter ckpt39000 balanced500 | 500 | 0.9120 | 0.8240 | 1.0000 | 0.9083 | 0.8515 | 1.0000 | 0.8267 | 直接拿 continued-pretraining adapter 上 test |
| Qwen3-8B base + pretrain adapter ckpt39000 renjiTest partial | 21294 | 0.9916 | 0.8250 | 0.9932 | 0.8300 | 0.8721 | 0.8134 | 0.8081 | 6 卡并行全量 test 的部分合并结果 |

## Qwen3-8B Pretrain Adapter + renjiTrain SFT

| Experiment | Samples | 准确率-病原 | 有害召回-病原 | 无害召回-病原 | 准确率-病例 | 有害召回-病例 | 无害召回-病例 | 有害全部召回病例比例 | Note |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Qwen3-8B harmful10pct ckpt400 dev500 | 500 | 0.9340 | 0.8680 | 1.0000 | 0.9588 | 0.9560 | 1.0000 | 0.6923 | 早期 checkpoint，召回提升有限 |
| Qwen3-8B harmful10pct ckpt500 dev500 | 500 | 0.9540 | 0.9080 | 1.0000 | 0.9691 | 0.9670 | 1.0000 | 0.7692 | 当前最佳 checkpoint |
| Qwen3-8B harmful10pct ckpt600 dev500 | 500 | 0.9360 | 0.8720 | 1.0000 | 0.9588 | 0.9560 | 1.0000 | 0.6813 | 训练继续后略回落 |
| Qwen3-8B harmful10pct ckpt700 dev500 | 500 | 0.9460 | 0.8920 | 1.0000 | 0.9588 | 0.9560 | 1.0000 | 0.7363 | 次优 |
| Qwen3-8B harmful10pct ckpt800 dev500 | 500 | 0.9460 | 0.8920 | 1.0000 | 0.9588 | 0.9560 | 1.0000 | 0.7363 | 次优 |
| Qwen3-8B harmful10pct ckpt896 dev500 | 500 | 0.9460 | 0.8920 | 1.0000 | 0.9588 | 0.9560 | 1.0000 | 0.7363 | 训练终点，不是最优点 |
| Qwen3-8B harmful10pct ckpt500 renjiTest full | 199210 | 0.9952 | 0.9334 | 0.9958 | 0.9769 | 0.9769 | 0.0000 | 0.8353 | 带“初步判断”提示版本，不是严格盲测 |
| Qwen3-8B harmful10pct nohint ckpt700 dev500 | 500 | 0.9440 | 0.8880 | 1.0000 | 0.9381 | 0.9341 | 1.0000 | 0.7143 | 去掉 prompt 里的“初步判断”，公平版起点 |
| Qwen3-8B harmful10pct nohint ckpt800 dev500 | 500 | 0.9580 | 0.9160 | 1.0000 | 0.9691 | 0.9670 | 1.0000 | 0.7912 | 显著优于 `700` |
| Qwen3-8B harmful10pct nohint ckpt900 dev500 | 500 | 0.9620 | 0.9240 | 1.0000 | 0.9691 | 0.9670 | 1.0000 | 0.8132 | `nohint` 最优 checkpoint |
| Qwen3-8B harmful10pct nohint ckpt1000 dev500 | 500 | 0.9560 | 0.9120 | 1.0000 | 0.9691 | 0.9670 | 1.0000 | 0.7802 | 训练继续后回落 |
| Qwen3-8B harmful10pct nohint ckpt1100 dev500 | 500 | 0.9540 | 0.9080 | 1.0000 | 0.9588 | 0.9560 | 1.0000 | 0.7692 | 继续回落 |
| Qwen3-8B harmful10pct nohint ckpt1194 dev500 | 500 | 0.9580 | 0.9160 | 1.0000 | 0.9691 | 0.9670 | 1.0000 | 0.7912 | 训练终点，不是最优点 |
| Qwen3-8B harmful10pct nohint ckpt900 renjiTest full | 199210 | 0.9906 | 0.9396 | 0.9910 | 0.9967 | 0.9967 | 0.0000 | 0.8501 | 当前最可信的公平版全量结果 |

## Leakage Audit

- 训练数据 `data/splits/renji_uuid_train_90_harmful10pct.jsonl` 与 `data/renjiTestLinchuangMianyi.jsonl.gz`：
  `UUID overlap = 0`，去掉最终 assistant label 后的 prompt 指纹重叠 `= 0`。
- 当前 `label_only` prompt 构造会保留历史 assistant 消息，只去掉最后一条最终标签：
  [`train/qwen35_formats.py`](../train/qwen35_formats.py)
- `renjiTest` 每条样本都带 `初步判断为：...`，且这条初步判断与最终标签一致率约 `99.29%`。
- 因此 `Qwen3-8B harmful10pct ckpt500 renjiTest full` 只能作为“带提示版本”结果记录，不能视为无金标盲测。
- 已补 `nohint` 数据链路：
  `scripts/strip_initial_judgement_from_jsonl.py` 会从 train/dev/test prompt 中移除 `初步判断` assistant 历史。

## Key Takeaways

- `Qwen3.5-9B` 当前最优区间仍是 `ckpt1200/1400`，不是训练终点 `ckpt2391`。
- 直接把当前迁入仓库的 `Qwen3-8B base + pretrain adapter` 拿来跑 `renjiTest`，在 `balanced500` 上弱于当前 `Qwen3.5-9B` 主线。
- 目前更值得继续推进的不是“预训练 8B 直接评测”，而是“预训练 8B + renjiTrain 微调”。
- `Qwen3-8B harmful10pct ckpt500` 已经把有害召回和病例级全召回明显拉高，但它的全量 `renjiTest` 结果带 prompt 提示泄漏，只能作“带提示版本”参考。
- `Qwen3-8B harmful10pct nohint ckpt900` 是当前 `8B` 最好的平衡点：
  相比带提示版，全量病原准确率下降，但有害召回略升，病例级“有害全部召回”也升到 `0.8501`，而且结果公平。
- `Qwen3.5-9B` 下一步不应直接重复完整长跑，而应先围绕 `1200/1400` 区间做 `nohint` 化与有害召回定向尝试。

## Result Sources

- `Qwen3.5-9B ckpt1200 balanced500`: eval=`infer/output/qwen35_checkpoint-1200_renji_test_balanced500_choicescore_eval.json` (yes), predictions=`infer/output/qwen35_checkpoint-1200_renji_test_balanced500_choicescore_predictions.jsonl` (yes)
- `Qwen3.5-9B ckpt1400 balanced500`: eval=`infer/output/qwen35_checkpoint-1400_renji_test_balanced500_choicescore_eval.json` (yes), predictions=`infer/output/qwen35_checkpoint-1400_renji_test_balanced500_choicescore_predictions.jsonl` (yes)
- `Qwen3.5-9B ckpt2391 balanced500`: eval=`infer/output/qwen35_checkpoint-2391_renji_test_balanced500_choicescore_eval.json` (yes), predictions=`infer/output/qwen35_checkpoint-2391_renji_test_balanced500_choicescore_predictions.jsonl` (yes)
- `Qwen3.5-9B ckpt1600 renjiTest partial`: eval=`infer/output/qwen35_renji_test_choicescore_eval_ckpt1600.json` (yes), predictions=`infer/output/qwen35_renji_test_choicescore_predictions_ckpt1600.jsonl` (yes)
- `Qwen3.5-9B ckpt2391 renjiTest partial`: eval=`infer/output/qwen35_renji_test_choicescore_eval_ckpt2391.json` (yes), predictions=`infer/output/qwen35_renji_test_choicescore_predictions_ckpt2391.jsonl` (yes)
- `Qwen3-8B harmful10pct ckpt500 dev500`: benchmark=`infer/output/qwen3_8b_harmful10pct_ckpt500_dev500_choicescore_eval_benchmark.json` (yes), predictions=`infer/output/qwen3_8b_harmful10pct_ckpt500_dev500_choicescore_predictions.jsonl` (yes)
- `Qwen3-8B harmful10pct ckpt500 renjiTest full`: eval=`infer/output/qwen3_8b_harmful10pct_ckpt500_renji_test_choicescore_eval.json` (yes), benchmark=`infer/output/qwen3_8b_harmful10pct_ckpt500_renji_test_choicescore_eval_benchmark.json` (yes), predictions=`infer/output/qwen3_8b_harmful10pct_ckpt500_renji_test_choicescore_predictions.jsonl` (yes)
- `Qwen3-8B harmful10pct nohint dev500 sweep`: benchmark=`infer/output/qwen3_8b_nohint_checkpoint-900_dev500_choicescore_eval_benchmark.json` (yes), predictions=`infer/output/qwen3_8b_nohint_checkpoint-900_dev500_choicescore_predictions.jsonl` (yes)
- `Qwen3-8B harmful10pct nohint renjiTest full`: eval=`infer/output/qwen3_8b_nohint_checkpoint-900_renji_test_choicescore_eval.json` (yes), benchmark=`infer/output/qwen3_8b_nohint_checkpoint-900_renji_test_choicescore_eval_benchmark.json` (yes), predictions=`infer/output/qwen3_8b_nohint_checkpoint-900_renji_test_choicescore_predictions.jsonl` (yes)

## Active Outputs

- `infer/output/qwen35_renji_test_choicescore_predictions_ckpt2391_parallel.shard*.jsonl`
- `infer/output/qwen3_8b_pretrain_renji_test_parallel_predictions.shard*.jsonl`
- `infer/output/parallel_logs/`

运行中的并行评测结束后，应把 `partial` 文件升级为最终汇总文件。
