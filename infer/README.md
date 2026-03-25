# Infer

`infer/` 现在只保留正式评测入口。

## 当前评测口径

- 当前正式评测都是 `label_only` 二分类
- 默认标签顺序是 `无害,有害`
- 当前主要看病原级准确率、有害召回、无害召回和病例级有害全召回比例

## `Qwen3.5-9B` 评测

单卡评测：

- `eval_qwen35_910.sh`
- `eval_qwen35_910.py`

并行评测：

- `eval_qwen35_parallel_910.sh`
- `eval_qwen35_renji_dev.sh`

默认直接评测 `Qwen3.5-9B renjiTrain` adapter：

```bash
./infer/run_qwen35_9b_eval_single_npu.sh
```

如果要看 UUID 级 dev 集：

```bash
python3 scripts/make_uuid_group_split.py \
  --input data/renjiTrainLinchuangMianyi.jsonl.gz \
  --train-output data/splits/renji_uuid_train_90.jsonl \
  --dev-output data/splits/renji_uuid_dev_10.jsonl \
  --dev-ratio 0.1 \
  --seed 42

./infer/eval_qwen35_renji_dev.sh
```

## `Qwen3-8B base + pretrain adapter` 评测

单卡评测：

- `eval_qwen_text_910.sh`
- `eval_qwen_text_910.py`

并行评测：

- `eval_qwen_text_parallel_910.sh`

默认路径配置在：

- [`config/qwen3_8b_pretrain_eval.env`](config/qwen3_8b_pretrain_eval.env)

其中：

- `model/Qwen3-8B` 是基座模型
- `model/adapters/qwen3_8b_pretrain` 是从 `/data/PMAID/PMAID` 迁入的 continued-pretraining adapter

直接运行：

```bash
./infer/run_qwen3_8b_eval_single_npu.sh
```

常用 wrapper：

- `run_qwen35_9b_eval_single_npu.sh`
- `run_qwen35_9b_eval_parallel_npu.sh`
- `run_qwen3_8b_eval_single_npu.sh`
- `run_qwen3_8b_eval_parallel_npu.sh`
- `run_qwen3_8b_pretrain_h10_nohint_dev_sweep.sh`
- `run_qwen3_8b_pretrain_h10_nohint_test_eval.sh`

## 并行结果合并与 benchmark

两条线的并行评测都依赖：

- `python3 scripts/merge_eval_predictions.py`
- `python3 scripts/benchmark_case_pathogen_metrics.py`

## 当前不再作为主线的内容

- Swift 推理
- 旧 demo / 简化推理脚本
- 旧的数据构造脚本的未提交扩展

## 命名说明

- 当前评测 wrapper 统一使用短名
- 卡数不再写入脚本名，实际并行卡数由 `ASCEND_RT_VISIBLE_DEVICES` 控制
