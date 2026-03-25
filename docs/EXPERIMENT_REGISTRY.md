# Experiment Registry

这份表把当前已经落地的训练和评测实验统一成一套规范命名，避免继续用含糊的“第一版”“recipe8b 那版”来交流。

## 当前统一规则

- 模型名放前面：`qwen35_9b` / `qwen3_8b_pretrain`
- 数据策略放中间：`sft` / `h10` / `orig_nohint`
- 提示策略单列：`hint` / `nohint`
- 特殊 recipe 再追加：`recipe8b`
- 训练和评测都默认是 `label_only`，目标标签是 `无害 / 有害`

## 训练实验

| Canonical ID | Status | Canonical Runner | Legacy Runner | Config | Output Dir |
| --- | --- | --- | --- | --- | --- |
| `qwen35_9b_sft` | completed | `train/run_qwen35_9b_sft.sh` | `train/run_qwen35_9b_sft.sh` | `train/config/qwen35_9b_sft.env` | `model/adapters/qwen35_9b_sft` |
| `qwen35_9b_h10_nohint` | completed | `train/run_qwen35_9b_h10_nohint.sh` | `train/run_qwen35_9b_h10_nohint.sh` | `train/config/qwen35_9b_h10_nohint.env` | `model/adapters/qwen35_9b_h10_nohint` |
| `qwen35_9b_h10_nohint_recipe8b` | completed | `train/run_qwen35_9b_h10_nohint_recipe8b.sh` | `train/run_qwen35_9b_h10_nohint_recipe8b.sh` | `train/config/qwen35_9b_h10_nohint_recipe8b.env` | `model/adapters/qwen35_9b_h10_nohint_recipe8b` |
| `qwen35_9b_orig_nohint_recipe8b` | paused at `checkpoint-2600` | `train/run_qwen35_9b_orig_nohint_recipe8b.sh` | `train/run_qwen35_9b_orig_nohint_recipe8b.sh` | `train/config/qwen35_9b_orig_nohint_recipe8b.env` | `model/adapters/qwen35_9b_orig_nohint_recipe8b` |
| `qwen3_8b_pretrain_sft` | completed | `train/run_qwen3_8b_pretrain_sft.sh` | `train/run_qwen3_8b_pretrain_sft.sh` | `train/config/qwen3_8b_pretrain_sft.env` | `model/adapters/qwen3_8b_pretrain_sft` |
| `qwen3_8b_pretrain_h10` | completed | `train/run_qwen3_8b_pretrain_h10.sh` | `train/run_qwen3_8b_pretrain_h10.sh` | `train/config/qwen3_8b_pretrain_h10.env` | `model/adapters/qwen3_8b_pretrain_h10` |
| `qwen3_8b_pretrain_h10_nohint` | completed | `train/run_qwen3_8b_pretrain_h10_nohint.sh` | `train/run_qwen3_8b_pretrain_h10_nohint.sh` | `train/config/qwen3_8b_pretrain_h10_nohint.env` | `model/adapters/qwen3_8b_pretrain_h10_nohint` |

## 评测入口

| Use Case | Canonical Runner | Legacy Runner | Notes |
| --- | --- | --- | --- |
| `Qwen3.5-9B` 单卡评测 | `infer/run_qwen35_9b_eval_single_npu.sh` | `infer/eval_qwen35_910.sh` | 默认 `label_only` |
| `Qwen3.5-9B` 多卡评测 | `infer/run_qwen35_9b_eval_parallel_npu.sh` | `infer/eval_qwen35_parallel_910.sh` | 并行 shard 合并 |
| `Qwen3-8B` 单卡评测 | `infer/run_qwen3_8b_eval_single_npu.sh` | `infer/eval_qwen_text_910.sh` | 默认 `label_only` |
| `Qwen3-8B` 多卡评测 | `infer/run_qwen3_8b_eval_parallel_npu.sh` | `infer/eval_qwen_text_parallel_910.sh` | 并行 shard 合并 |
| `Qwen3-8B h10 nohint` dev sweep | `infer/run_qwen3_8b_pretrain_h10_nohint_dev_sweep.sh` | `infer/run_qwen3_8b_pretrain_h10_nohint_dev_sweep.sh` | 扫 checkpoint |
| `Qwen3-8B h10 nohint` full test | `infer/run_qwen3_8b_pretrain_h10_nohint_test_eval.sh` | `infer/run_qwen3_8b_pretrain_h10_nohint_test_eval.sh` | 公平测试集 |

## 当前默认汇报结果

| Canonical ID | Official Split | Benchmark |
| --- | --- | --- |
| `qwen3_8b_pretrain_h10_nohint` | `renjiTest full nohint` | `infer/output/qwen3_8b_nohint_checkpoint-900_renji_test_choicescore_eval_benchmark.json` |
| `qwen35_9b_h10_nohint_recipe8b` | `renjiTest full nohint` | `infer/output/qwen35_9b_8bstyle_ckpt400_renji_test_nohint_choicescore_eval_benchmark.json` |

## 暂不纳入提交的活动资产

- `qwen35_9b_orig_nohint_recipe8b`
- 当前已人工暂停，最新可恢复 checkpoint 为 `checkpoint-2600`
- 停止时训练进度约 `2630 / 2910`，`epoch ~= 1.808`
- 该实验对应的训练日志
- 该实验尚未完成 `dev500 nohint` / `renjiTest` 正式评测
