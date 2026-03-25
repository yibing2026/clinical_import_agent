# Qwen3-8B 三个版本记录与 Qwen3.5-9B 下一步

这份文档只回答两个问题：

1. 当前 `Qwen3-8B pretrain + renjiTrain` 到底跑了哪三版，各自做法和结果是什么。
2. `Qwen3.5-9B` 现在还值得做哪些尝试，优先级怎么排。

## Qwen3-8B 当前三版

### 版本 1: 直接拿 pretrain adapter 做评测

- 做法：
  基座 `model/Qwen3-8B` 加载 continued-pretraining adapter `model/adapters/qwen3_8b_pretrain`，不做 `renjiTrain` SFT。
- 目的：
  建立 `8B` 迁入 adapter 的纯基线。
- 结论：
  这条线弱于后续 `renjiTrain SFT`，只适合作为下界参考，不适合继续投入。

### 版本 2: harmful10pct 带提示版

- 做法：
  在 pretrain adapter 基础上做 `renjiTrain` SFT，训练集是 `harmful10pct` 重采样版。
- 训练入口：
  `train/run_qwen3_8b_pretrain_h10.sh`
- 训练特征：
  prompt 会保留历史 assistant 消息，因此样本里的 `初步判断为：...` 也会被模型看到。
- dev500 最优：
  `checkpoint-500`
- 结果：
  `dev500` 最优点能明显把有害召回拉起来。
  `renjiTest` 全量也很好看，但这是带提示版本，不是严格公平结果。

关键结果：

| Version | Split | Checkpoint | 准确率-病原 | 有害召回-病原 | 无害召回-病原 | 有害全部召回病例比例 | Note |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| harmful10pct 带提示 | dev500 | ckpt500 | 0.9540 | 0.9080 | 1.0000 | 0.7692 | 带提示版最优点 |
| harmful10pct 带提示 | renjiTest full | ckpt500 | 0.9952 | 0.9334 | 0.9958 | 0.8353 | 受 `初步判断` 提示污染，不能当盲测 |

### 版本 3: harmful10pct nohint 公平版

- 做法：
  训练前先从 train/dev/test prompt 里移除 assistant 历史中的 `初步判断`。
- 数据处理：
  `scripts/strip_initial_judgement_from_jsonl.py`
- 训练入口：
  `train/run_qwen3_8b_pretrain_h10_nohint.sh`
- 评测脚本：
  `infer/run_qwen3_8b_pretrain_h10_nohint_dev_sweep.sh`
  `infer/run_qwen3_8b_pretrain_h10_nohint_test_eval.sh`
- 结论：
  这是当前最可信的一版。最优 checkpoint 是 `900`，且终点 `1194` 已经回落。

关键结果：

| Version | Split | Checkpoint | 准确率-病原 | 有害召回-病原 | 无害召回-病原 | 有害全部召回病例比例 | Note |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| harmful10pct nohint | dev500 | ckpt700 | 0.9440 | 0.8880 | 1.0000 | 0.7143 | 起点 |
| harmful10pct nohint | dev500 | ckpt800 | 0.9580 | 0.9160 | 1.0000 | 0.7912 | 明显提升 |
| harmful10pct nohint | dev500 | ckpt900 | 0.9620 | 0.9240 | 1.0000 | 0.8132 | 最优点 |
| harmful10pct nohint | dev500 | ckpt1000 | 0.9560 | 0.9120 | 1.0000 | 0.7802 | 回落 |
| harmful10pct nohint | dev500 | ckpt1100 | 0.9540 | 0.9080 | 1.0000 | 0.7692 | 继续回落 |
| harmful10pct nohint | dev500 | ckpt1194 | 0.9580 | 0.9160 | 1.0000 | 0.7912 | 终点，不是最优 |
| harmful10pct nohint | renjiTest full | ckpt900 | 0.9906 | 0.9396 | 0.9910 | 0.8501 | 当前最可信的线上结果 |

## 三版怎么理解

- 如果只看“数字最好看”，带提示版 `renjiTest` 更高，但它不公平。
- 如果看“可信结果”，应该默认使用 `harmful10pct nohint ckpt900 renjiTest full`。
- 如果看“这条线有没有价值”，答案是有。
  `8B pretrain + renjiTrain SFT` 已经明显强于“只拿 pretrain adapter 直接评测”。

## 当前建议对外口径

- `Qwen3-8B` 对外默认报 `harmful10pct nohint ckpt900 renjiTest full`。
- 带提示版只作为内部对照，不作为正式盲测结果。
- `nohint` 这条线应继续坚持“先扫 checkpoint，再跑全量 test”，不要再默认拿训练终点。

## Qwen3.5-9B 当前状态

- 当前主线最好区间仍在 `ckpt1200/1400`，不是终点 `2391`。
- 当前训练配置仍是原始 `label_only` 数据链路：
  `train/config/qwen35_9b_sft.env`
- prompt 构造和 `8B` 同源：
  `train/qwen35_formats.py`
- 这意味着只要数据里保留 `初步判断`，`9B` 也会吃到这个提示。

## Qwen3.5-9B 最值得做的尝试

### 优先级 1: 先做 nohint 版评测

- 原因：
  现有 `9B` 最强结果主要来自 `balanced500`，但全量 `renjiTest` 如果沿用原数据，同样会有 prompt 提示问题。
- 最小动作：
  先生成 `renjiTest_nohint`，直接评 `ckpt1200/1400/2391`。
- 价值：
  这是最低成本、信息量最大的动作，能先回答 `9B` 在公平条件下真实有多强。

### 优先级 2: 做 nohint 训练版，而不是重复原版长跑

- 原因：
  当前 `9B` 最优点已经很明确在中段，重跑原版整段长训价值不高。
- 建议：
  直接复制一份 `qwen35_9b_sft.env` 的 `nohint` 配置，训练数据先去掉 `初步判断`。
- 重点：
  训练结束后优先扫 `1000-1500` 区间，不要默认以终点为准。

### 优先级 3: 轻量 harmful 重采样

- 原因：
  `8B harmful10pct` 已经证明“轻度提高有害占比”对有害召回有帮助。
- 建议：
  对 `9B nohint` 先试一版温和重采样，优先 `5%-10%` 的 harmful 增强，不要一上来做太激进版本。
- 判断标准：
  以 `病原有害召回` 和 `有害全部召回病例比例` 为主，同时盯住 `病原准确率` 别明显掉。

### 优先级 4: 缩短训练区间，围绕中段 checkpoint 做选择

- 现象：
  `9B` 当前最优点不在终点，说明现在这套参数下继续训练会有回落。
- 建议：
  不必把 `2391` 当目标。
  下一轮更适合把训练预算集中在能覆盖 `1000-1500` 的区间，然后用 dev 选点。

### 优先级 5: 最后再考虑 LoRA / LR 小范围调参

- 当前配置：
  `lr=5e-5`, `lora_rank=8`, `lora_alpha=16`, `dropout=0.05`
- 判断：
  这组参数已经能训通，也能出强点，不是第一矛盾。
- 如果前四项做完还要追：
  再考虑 `rank 16` 或把 `lr` 降到 `3e-5` 这种小范围尝试。

## 推荐执行顺序

1. 先给 `Qwen3.5-9B ckpt1200/1400/2391` 跑 `renjiTest_nohint` 公平评测。
2. 如果公平评测后 `9B` 仍明显领先，就补一版 `Qwen3.5-9B nohint` 训练。
3. 在 `9B nohint` 上追加一版轻量 `harmful5-10%` 重采样。
4. 全程沿用“先扫 checkpoint，再跑全量 test”的流程，不再默认训练终点。

## 直接可用的结果文件

- 带提示版：
  `infer/output/qwen3_8b_harmful10pct_ckpt500_renji_test_choicescore_eval_benchmark.json`
- 公平版 dev sweep 最优：
  `infer/output/qwen3_8b_nohint_checkpoint-900_dev500_choicescore_eval_benchmark.json`
- 公平版全量 test：
  `infer/output/qwen3_8b_nohint_checkpoint-900_renji_test_choicescore_eval_benchmark.json`
