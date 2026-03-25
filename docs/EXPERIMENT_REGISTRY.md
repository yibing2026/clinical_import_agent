# Experiment Registry

这份表把当前已经落地的训练和评测实验统一成一套规范命名，避免继续用含糊的“第一版”“8B-style 那版”“14 卡那版”来交流。

## 当前统一规则

- 模型名放前面：`qwen35_9b` / `qwen3_8b_pretrain`
- 数据策略放中间：`original` / `h10`
- 提示策略单列：`hint` / `nohint`
- 资源和 recipe 放后面：`14card` / `16card_8bstyle` / `8card`
- 训练和评测都默认是 `label_only`，目标标签是 `无害 / 有害`

## 训练实验

| Canonical ID | Status | Canonical Runner | Legacy Runner | Config | Output Dir |
| --- | --- | --- | --- | --- | --- |
| `qwen35_9b_original_16card` | completed | `train/run_qwen35_9b_original_16card.sh` | `train/run_qwen35_16card.sh` | `train/config/qwen35_9b_renji_label.env` | `model/adapters/qwen35_9b_renji_label` |
| `qwen35_9b_h10_nohint_14card` | completed | `train/run_qwen35_9b_h10_nohint_14card.sh` | `train/run_qwen35_14card_harmful10pct_nohint.sh` | `train/config/qwen35_9b_renji_label_harmful10pct_nohint.env` | `model/adapters/qwen35_9b_renji_label_harmful10pct_nohint_14card` |
| `qwen35_9b_h10_nohint_16card_8bstyle` | completed | `train/run_qwen35_9b_h10_nohint_16card_8bstyle.sh` | `train/run_qwen35_16card_harmful10pct_nohint_8bstyle.sh` | `train/config/qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle.env` | `model/adapters/qwen35_9b_renji_label_harmful10pct_nohint_16card_8bstyle` |
| `qwen35_9b_original_nohint_16card_8bstyle` | running | `train/run_qwen35_9b_original_nohint_16card_8bstyle.sh` | `train/run_qwen35_16card_nohint_8bstyle.sh` | `train/config/qwen35_9b_renji_label_nohint_16card_8bstyle.env` | `model/adapters/qwen35_9b_renji_label_nohint_16card_8bstyle` |
| `qwen3_8b_pretrain_original_14card` | completed | `train/run_qwen3_8b_pretrain_original_14card.sh` | `train/run_qwen3_8b_pretrain_14card.sh` | `train/config/qwen3_8b_pretrain_renji_swift_14card.env` | `model/adapters/qwen3_8b_pretrain_renji_label_swift` |
| `qwen3_8b_pretrain_h10_nohint_8card` | completed | `train/run_qwen3_8b_pretrain_h10_nohint_8card.sh` | `train/run_qwen3_8b_pretrain_8card_nohint.sh` | `train/config/qwen3_8b_pretrain_renji_swift_8card_harmful10pct_nohint.env` | `model/adapters/qwen3_8b_pretrain_renji_label_swift_harmful10pct_nohint_6card` |

## 评测入口

| Use Case | Canonical Runner | Legacy Runner | Notes |
| --- | --- | --- | --- |
| `Qwen3.5-9B` 单卡评测 | `infer/run_qwen35_9b_eval_single_npu.sh` | `infer/eval_qwen35_910.sh` | 默认 `label_only` |
| `Qwen3.5-9B` 多卡评测 | `infer/run_qwen35_9b_eval_parallel_npu.sh` | `infer/eval_qwen35_parallel_910.sh` | 并行 shard 合并 |
| `Qwen3-8B` 单卡评测 | `infer/run_qwen3_8b_eval_single_npu.sh` | `infer/eval_qwen_text_910.sh` | 默认 `label_only` |
| `Qwen3-8B` 多卡评测 | `infer/run_qwen3_8b_eval_parallel_npu.sh` | `infer/eval_qwen_text_parallel_910.sh` | 并行 shard 合并 |
| `Qwen3-8B h10 nohint` dev sweep | `infer/run_qwen3_8b_pretrain_h10_nohint_dev500_sweep.sh` | `infer/run_qwen3_8b_nohint_dev_sweep.sh` | 扫 checkpoint |
| `Qwen3-8B h10 nohint` full test | `infer/run_qwen3_8b_pretrain_h10_nohint_renjitest_eval.sh` | `infer/run_qwen3_8b_nohint_test_eval.sh` | 公平测试集 |

## 当前默认汇报结果

| Canonical ID | Official Split | Benchmark |
| --- | --- | --- |
| `qwen3_8b_pretrain_h10_nohint_8card` | `renjiTest full nohint` | `infer/output/qwen3_8b_nohint_checkpoint-900_renji_test_choicescore_eval_benchmark.json` |
| `qwen35_9b_h10_nohint_16card_8bstyle` | `renjiTest full nohint` | `infer/output/qwen35_9b_8bstyle_ckpt400_renji_test_nohint_choicescore_eval_benchmark.json` |

## 暂不纳入提交的活动资产

- `qwen35_9b_original_nohint_16card_8bstyle`
- 该实验对应的训练日志
- 该实验正在生成中的 `dev500 nohint` 评测结果
