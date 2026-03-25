# Train Config

这里放训练侧配置文件。

当前保留：

- `ascend_910.env`
  - Ascend 运行环境参数
- `base_model.env`
  - 共享的基础模型默认值
- `qwen35_9b_sft.env`
  - `Qwen3.5-9B renji SFT` 正式训练配置
- `qwen35_9b_h10_nohint.env`
  - `Qwen3.5-9B harmful10pct nohint` 配置
- `qwen35_9b_h10_nohint_recipe8b.env`
  - `Qwen3.5-9B harmful10pct nohint` 的 recipe8b 配置
- `qwen35_9b_orig_nohint_recipe8b.env`
  - `Qwen3.5-9B original nohint` 的 recipe8b 配置
- `qwen3_8b_pretrain_sft.env`
  - `Qwen3-8B pretrain + renjiTrain` 原始分布配置
- `qwen3_8b_pretrain_h10.env`
  - `Qwen3-8B pretrain + harmful10pct` 配置
- `qwen3_8b_pretrain_h10_nohint.env`
  - `Qwen3-8B pretrain + harmful10pct nohint` 配置
