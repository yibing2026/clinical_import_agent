# Submission Candidates

这份清单只列“现在可以提交”的稳定内容。运行中的任务和中间产物明确排除。

## 1. 建议提交的代码与文档

- 根入口和说明：
  - `README.md`
  - `.gitignore`
- 训练链路：
  - `train/train_qwen35_9b_npu.py`
  - `train/train_qwen35_9b_npu.sh`
  - `train/train_qwen3_8b_pretrain_swift.sh`
  - `train/swift_sft_entry.py`
  - `train/qwen35_formats.py`
  - `train/README.md`
  - `train/config/*.env`
- 新增的规范命名 wrapper：
  - `train/run_qwen35_9b_original_16card.sh`
  - `train/run_qwen35_9b_h10_nohint_14card.sh`
  - `train/run_qwen35_9b_original_nohint_16card_8bstyle.sh`
  - `train/run_qwen35_9b_h10_nohint_16card_8bstyle.sh`
  - `train/run_qwen3_8b_pretrain_original_14card.sh`
  - `train/run_qwen3_8b_pretrain_h10_nohint_8card.sh`
- 评测链路：
  - `infer/eval_qwen35_910.py`
  - `infer/eval_qwen35_910.sh`
  - `infer/eval_qwen35_parallel_910.sh`
  - `infer/eval_qwen35_renji_dev.sh`
  - `infer/eval_qwen_text_910.py`
  - `infer/eval_qwen_text_910.sh`
  - `infer/eval_qwen_text_parallel_910.sh`
  - `infer/README.md`
  - `infer/config/qwen3_8b_pretrain_eval.env`
- 新增的规范命名评测 wrapper：
  - `infer/run_qwen35_9b_eval_single_npu.sh`
  - `infer/run_qwen35_9b_eval_parallel_npu.sh`
  - `infer/run_qwen3_8b_eval_single_npu.sh`
  - `infer/run_qwen3_8b_eval_parallel_npu.sh`
  - `infer/run_qwen3_8b_pretrain_h10_nohint_dev500_sweep.sh`
  - `infer/run_qwen3_8b_pretrain_h10_nohint_renjitest_eval.sh`
- 公共脚本：
  - `scripts/benchmark_case_pathogen_metrics.py`
  - `scripts/make_uuid_group_split.py`
  - `scripts/merge_eval_predictions.py`
  - `scripts/rebalance_binary_jsonl.py`
  - `scripts/strip_initial_judgement_from_jsonl.py`
  - `scripts/tune_harmful_bias.py`
- 结果与索引文档：
  - `docs/README.md`
  - `docs/PROJECT_LAYOUT.md`
  - `docs/RESULTS_SUMMARY.md`
  - `docs/QWEN8B_THREE_VERSIONS_AND_QWEN35_NEXT.md`
  - `docs/ALL_RESULTS_WITH_REFERENCES.md`
  - `docs/EXPERIMENT_REGISTRY.md`
  - `docs/SUBMISSION_CANDIDATES.md`

## 2. 建议一并提交的 DVC 指针

- 基座模型：
  - `model/Qwen3.5-9B.dvc`
  - `model/Qwen3-8B.dvc`
- 已稳定 adapter：
  - `model/adapters/qwen35_9b_renji_label.dvc`
  - `model/adapters/qwen3_8b_pretrain.dvc`
- 已稳定原始数据与主 split：
  - `data/renjiTrainLinchuangMianyi.jsonl.gz.dvc`
  - `data/renjiTestLinchuangMianyi.jsonl.gz.dvc`
  - `data/splits/renji_uuid_train_90.jsonl.dvc`
  - `data/splits/renji_uuid_dev_10.jsonl.dvc`

## 3. 暂不提交

- 训练日志：
  - `train/logs/*`
- 评测输出：
  - `infer/output/*`
- 活动中的模型目录：
  - `model/adapters/qwen35_9b_renji_label_nohint_16card_8bstyle`
- 活动中的评测任务：
  - `qwen35_9b_nohint_full_ckpt2000_dev500_nohint_*`
- 本地缓存和运行产物：
  - `__pycache__/`
  - `.venv/`
  - `.dvc/cache/`
  - `kernel_meta/`

## 4. 如果你同意，我下一步会做什么

1. 先只 `git add` 第 1 节和第 2 节里的稳定文件。
2. 不把第 3 节中的任何运行产物纳入 commit。
3. 在 commit 前把 `git diff --cached --stat` 和分组文件列表再给你过一遍。
