# Docs

文档入口现在只保留 8 份：

1. 项目总入口
   [`../README.md`](../README.md)
2. 项目布局
   [`PROJECT_LAYOUT.md`](PROJECT_LAYOUT.md)
3. 训练入口
   [`../train/README.md`](../train/README.md)
4. 评测入口
   [`../infer/README.md`](../infer/README.md)
5. 结果摘要
   [`RESULTS_SUMMARY.md`](RESULTS_SUMMARY.md)
6. `Qwen3-8B` 三版记录与 `Qwen3.5-9B` 下一步
   [`QWEN8B_THREE_VERSIONS_AND_QWEN35_NEXT.md`](QWEN8B_THREE_VERSIONS_AND_QWEN35_NEXT.md)
7. 实验注册表
   [`EXPERIMENT_REGISTRY.md`](EXPERIMENT_REGISTRY.md)
8. 提交清单
   [`SUBMISSION_CANDIDATES.md`](SUBMISSION_CANDIDATES.md)

## 当前主线

- `Qwen3.5-9B renji SFT`：已完成训练与正式评测接入
- `Qwen3-8B base + pretrain adapter`：当前只保留 pretrain adapter 评测入口，等待同类 `renjiTrain` SFT 接上
- 当前所有正式任务都是 `label_only` 二分类：`无害 / 有害`

## 当前应优先看的信息

- 仓库结构和保留脚本：[`PROJECT_LAYOUT.md`](PROJECT_LAYOUT.md)
- `Qwen3.5-9B` 训练入口：[`../train/README.md`](../train/README.md)
- `Qwen3.5-9B` 与 `Qwen3-8B base + pretrain adapter` 的评测入口：[`../infer/README.md`](../infer/README.md)
- 当前实验结论：[`RESULTS_SUMMARY.md`](RESULTS_SUMMARY.md)
- `8B` 三版做法与 `9B` 下一步建议：[`QWEN8B_THREE_VERSIONS_AND_QWEN35_NEXT.md`](QWEN8B_THREE_VERSIONS_AND_QWEN35_NEXT.md)
- 规范命名和资产映射：[`EXPERIMENT_REGISTRY.md`](EXPERIMENT_REGISTRY.md)
- 计划提交内容：[`SUBMISSION_CANDIDATES.md`](SUBMISSION_CANDIDATES.md)
