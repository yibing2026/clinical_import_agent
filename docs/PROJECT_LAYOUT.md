# Project Layout

这次整理后的目标很简单：让仓库只围绕两条 `renjiTrain` 主线展开，不再把历史 demo、兼容推理、临时分析和运行产物混在一起。

## 当前主线

- `Qwen3.5-9B renji SFT`
  - `model/Qwen3.5-9B`
  - `renjiTrain` SFT 已完成
  - 正式训练与评测入口都保留
- `Qwen3-8B base + pretrain adapter`
  - `model/Qwen3-8B` 是基座模型
  - `model/adapters/qwen3_8b_pretrain` 来自 `/data/PMAID/PMAID` 的 continued pretraining 产物
  - 当前保留的是 pretrain adapter 的评测入口
  - 目的只有一个：给后续 `renjiTrain` SFT 做对照

## 目录说明

`docs/`

- 只保留总入口、布局说明、结果摘要

`train/`

- 保留两条正式训练链路：`Qwen3.5-9B` 和 `Qwen3-8B pretrain`
- 活跃入口是 `run_qwen35_9b_*` 与 `run_qwen3_8b_pretrain_*`
- 实际执行脚本是 `train_qwen35_9b_npu.sh` / `train_qwen35_9b_npu.py` 和 `train_qwen3_8b_pretrain_swift.sh`

`infer/`

- 只保留正式评测脚本
- `eval_qwen35_*` 负责 `Qwen3.5-9B`
- `eval_qwen_text_*` 负责现成 `Qwen3-8B base + pretrain adapter`
- `infer/config/qwen3_8b_pretrain_eval.env` 专门放这一条评测线的默认路径

`model/`

- 基座模型和 adapter 目录
- 当前最重要的目录是：
  - `model/Qwen3.5-9B`
  - `model/adapters/qwen35_9b_sft`
  - `model/Qwen3-8B`
  - `model/adapters/qwen3_8b_pretrain`

`scripts/`

- 只保留安装、UUID 切分、并行结果合并和 benchmark

`analysis/`

- 仓库里已提交的历史分析目录继续保留
- 新的分析草稿和 R Markdown 不再放进当前主线

`data/`

- 只保留占位和 split 输出位置

## 当前应继续使用的脚本

环境与安装：

- `deploy.sh`
- `train/setup_ascend_uv.sh`
- `scripts/install_qwen35_9b.sh`

训练：

- `train/run_qwen35_9b_sft.sh`
- `train/run_qwen35_9b_h10_nohint.sh`
- `train/run_qwen35_9b_h10_nohint_recipe8b.sh`
- `train/run_qwen35_9b_orig_nohint_recipe8b.sh`
- `train/run_qwen3_8b_pretrain_sft.sh`
- `train/run_qwen3_8b_pretrain_h10.sh`
- `train/run_qwen3_8b_pretrain_h10_nohint.sh`
- `train/train_qwen35_9b_npu.sh`
- `train/train_qwen35_9b_npu.py`
- `train/train_qwen3_8b_pretrain_swift.sh`
- `train/config/qwen35_9b_sft.env`
- `train/config/qwen35_9b_h10_nohint.env`
- `train/config/qwen35_9b_h10_nohint_recipe8b.env`
- `train/config/qwen35_9b_orig_nohint_recipe8b.env`
- `train/config/qwen3_8b_pretrain_sft.env`
- `train/config/qwen3_8b_pretrain_h10.env`
- `train/config/qwen3_8b_pretrain_h10_nohint.env`

评测：

- `infer/eval_qwen35_910.sh`
- `infer/eval_qwen35_910.py`
- `infer/eval_qwen35_parallel_910.sh`
- `infer/eval_qwen35_renji_dev.sh`
- `infer/eval_qwen_text_910.sh`
- `infer/eval_qwen_text_910.py`
- `infer/eval_qwen_text_parallel_910.sh`
- `infer/config/qwen3_8b_pretrain_eval.env`

辅助脚本：

- `scripts/make_uuid_group_split.py`
- `scripts/merge_eval_predictions.py`
- `scripts/benchmark_case_pathogen_metrics.py`

## 这次明确移出主线的内容

- 旧 demo / 简化推理脚本的未提交改动
- 临时分析文档和额外策略文档
- 训练日志、`kernel_meta`、`__pycache__`、`.venv` 这类运行产物
