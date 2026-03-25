# Adapters

这个目录只放 adapter 权重。

当前保留两条线：

- `qwen35_9b_sft`
  - `Qwen3.5-9B renji SFT` adapter
- `qwen3_8b_pretrain`
  - 从 `/data/PMAID/PMAID` 迁入的 continued-pretraining adapter
- `qwen3_8b_pretrain_sft`
  - `Qwen3-8B pretrain + renjiTrain` 原始分布 SFT
- `qwen3_8b_pretrain_h10`
  - `Qwen3-8B pretrain + harmful10pct`
- `qwen3_8b_pretrain_h10_nohint`
  - `Qwen3-8B pretrain + harmful10pct nohint`

注意：

- `qwen3_8b_pretrain` 不是 `renjiTrain` SFT adapter
- 如果后续做 `Qwen3-8B + renjiTrain SFT`，应新建单独目录，不覆盖这里
