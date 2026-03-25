# Model

训练和评测相关模型材料统一放在 `model/`。

## 当前目录

- `Qwen3.5-9B/`
  - 当前主线基座模型
- `Qwen3-8B/`
  - 对照线基座模型
- `adapters/qwen35_9b_sft/`
  - `Qwen3.5-9B renji SFT` 的正式 adapter
- `adapters/qwen3_8b_pretrain/`
  - 从 `/data/PMAID/PMAID` 迁入的 continued-pretraining adapter
- `adapters/qwen3_8b_pretrain_sft/`
  - `Qwen3-8B pretrain + renjiTrain` 原始分布 SFT adapter
- `adapters/qwen3_8b_pretrain_h10/`
  - `Qwen3-8B pretrain + harmful10pct` adapter
- `adapters/qwen3_8b_pretrain_h10_nohint/`
  - `Qwen3-8B pretrain + harmful10pct nohint` adapter
- `merged/`
  - 预留目录，当前主线没有依赖它

## 命名约定

- `Qwen3.5-9B renji SFT`
  - base: `model/Qwen3.5-9B`
  - adapter: `model/adapters/qwen35_9b_sft`
- `Qwen3-8B base + pretrain adapter`
  - base: `model/Qwen3-8B`
  - adapter: `model/adapters/qwen3_8b_pretrain`
- 后续如果继续做 `Qwen3-8B + renjiTrain SFT`
  - 应新建独立 adapter 目录
  - 不要覆盖 `qwen3_8b_pretrain`

## 当前建议

- 不再使用 `switch_base_model.sh` 这类全局切换入口
- 每条模型线都通过各自的配置文件显式指定 base 和 adapter
- 当前真正会用到的目录只有：
  - `model/Qwen3.5-9B`
  - `model/Qwen3-8B`
  - `model/adapters/qwen35_9b_sft`
  - `model/adapters/qwen3_8b_pretrain`
  - `model/adapters/qwen3_8b_pretrain_sft`
  - `model/adapters/qwen3_8b_pretrain_h10`
  - `model/adapters/qwen3_8b_pretrain_h10_nohint`
