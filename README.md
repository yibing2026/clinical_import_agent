# PMAID

PMAID 现在只保留和 `renjiTrain` SFT 直接相关的主线代码。

## 当前任务口径

- 当前正式训练和正式评测都走 `label_only` 监督
- 模型输出空间固定为二分类：`无害 / 有害`
- 当前这批分数不评生成式长文本解释，只评最终 label

## 当前两条模型线

- `Qwen3.5-9B renji SFT`
  - 基座模型已在本仓库就位
  - `renjiTrain` SFT 已完成
  - 当前正式训练入口仍然是这一条线
- `Qwen3-8B base + pretrain adapter`
  - `model/Qwen3-8B` 是基座模型
  - `model/adapters/qwen3_8b_pretrain` 是从 `/data/PMAID/PMAID` 迁入的 continued-pretraining adapter
  - 目前仓库里保留的是这套 pretrain adapter 的评测入口
  - 下一步目标是接上同样的 `renjiTrain` SFT
  - 这条线暂时不再混入旧 demo、旧小任务训练和历史兼容脚本

## 推荐阅读顺序

1. 项目总入口：当前页
2. 项目结构：[`docs/PROJECT_LAYOUT.md`](docs/PROJECT_LAYOUT.md)
3. 训练入口：[`train/README.md`](train/README.md)
4. 评测入口：[`infer/README.md`](infer/README.md)
5. 实验注册表：[`docs/EXPERIMENT_REGISTRY.md`](docs/EXPERIMENT_REGISTRY.md)
6. 提交清单：[`docs/SUBMISSION_CANDIDATES.md`](docs/SUBMISSION_CANDIDATES.md)
7. 结果摘要：[`docs/RESULTS_SUMMARY.md`](docs/RESULTS_SUMMARY.md)

## 快速开始

安装依赖：

```bash
./deploy.sh
```

初始化昇腾 910 环境：

```bash
./train/setup_ascend_uv.sh
```

下载 `Qwen3.5-9B`：

```bash
./scripts/install_qwen35_9b.sh
```

启动 `Qwen3.5-9B` 原始分布 16 卡 SFT：

```bash
./train/run_qwen35_9b_original_16card.sh
```

启动 `Qwen3-8B pretrain + 原始分布 SFT` 的 14 卡 `swift sft`：

```bash
./train/run_qwen3_8b_pretrain_original_14card.sh
```

评测 `Qwen3.5-9B renji` adapter：

```bash
./infer/run_qwen35_9b_eval_single_npu.sh
```

评测 `Qwen3-8B base + pretrain adapter`：

```bash
./infer/run_qwen3_8b_eval_single_npu.sh
```

## 当前保留的正式入口

环境与安装：

- `./deploy.sh`
- `./train/setup_ascend_uv.sh`
- `./scripts/install_qwen35_9b.sh`

训练：

- `./train/run_qwen35_9b_original_16card.sh`
- `./train/run_qwen35_9b_h10_nohint_14card.sh`
- `./train/run_qwen35_9b_original_nohint_16card_8bstyle.sh`
- `./train/run_qwen35_9b_h10_nohint_16card_8bstyle.sh`
- `./train/run_qwen3_8b_pretrain_original_14card.sh`
- `./train/run_qwen3_8b_pretrain_h10_nohint_8card.sh`
- `./train/train_qwen35_9b_npu.sh`
- `./train/train_qwen35_9b_npu.py`
- `./train/train_qwen3_8b_pretrain_swift.sh`

评测：

- `./infer/run_qwen35_9b_eval_single_npu.sh`
- `./infer/run_qwen35_9b_eval_parallel_npu.sh`
- `./infer/eval_qwen35_renji_dev.sh`
- `./infer/run_qwen3_8b_eval_single_npu.sh`
- `./infer/run_qwen3_8b_eval_parallel_npu.sh`
- `./infer/run_qwen3_8b_pretrain_h10_nohint_dev500_sweep.sh`
- `./infer/run_qwen3_8b_pretrain_h10_nohint_renjitest_eval.sh`

辅助脚本：

- `python3 scripts/make_uuid_group_split.py`
- `python3 scripts/merge_eval_predictions.py`
- `python3 scripts/benchmark_case_pathogen_metrics.py`

## 当前项目状态

- `Qwen3.5-9B` 的 `renjiTrain` SFT 已完成，训练终点 checkpoint 为 `2391`
- `Qwen3.5-9B` 在 `balanced500` 上较优 checkpoint 仍然落在 `1200/1400`
- `Qwen3-8B base + pretrain adapter` 直接评测已接入，但当前结论仍是“应继续做 `renjiTrain` SFT”
- 可提交资产和排除项见 [`docs/SUBMISSION_CANDIDATES.md`](docs/SUBMISSION_CANDIDATES.md)
- 关键结果见 [`docs/RESULTS_SUMMARY.md`](docs/RESULTS_SUMMARY.md)

## 目录

```text
PMAID/
├── docs/                      # 项目结构与结果摘要
├── train/                     # 正式训练脚本、配置、日志过滤器
├── infer/                     # 正式评测脚本
├── model/                     # 基座模型与 adapter
├── scripts/                   # 安装、切分、结果合并、benchmark
├── analysis/                  # 已提交的历史分析目录
├── data/                      # 本仓库内拆分数据占位
├── .python-version
├── pyproject.toml
└── deploy.sh
```
