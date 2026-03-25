# Data

`data/` 只放当前项目内需要随仓库一起走的相对路径数据和 split。

当前关键文件：

- `renjiTrainLinchuangMianyi.jsonl.gz`
  - `Qwen3.5-9B renji SFT` 默认训练数据
- `renjiTestLinchuangMianyi.jsonl.gz`
  - 两条模型线默认评测数据
- `splits/`
  - UUID 级切分和 benchmark 子集

当前约定：

- 大文件模型放 `model/`
- 数据集放 `data/`
- 不再默认依赖 `/data/PMAID/PMAID` 或 `/mnt3/mltest/PMAID/PMAID` 的绝对路径
