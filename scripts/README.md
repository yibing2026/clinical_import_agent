# Scripts

这个目录只保留当前主线真正需要的辅助脚本。

当前保留：

- `bootstrap_uv.sh`
  - 初始化 `uv` 环境和目录
- `install_qwen35_9b.sh`
  - 下载 `Qwen3.5-9B`
- `make_uuid_group_split.py`
  - 生成 `renji` 的 UUID 级 train/dev 切分
- `merge_eval_predictions.py`
  - 合并并行评测输出
- `benchmark_case_pathogen_metrics.py`
  - 生成 benchmark 指标

原则：

- 训练主入口放 `train/`
- 评测主入口放 `infer/`
- 这里只放辅助脚本
