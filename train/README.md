# Train

`train/` 现在只保留正式训练入口。

## 当前训练口径

- 当前正式训练都是 `label_only` 监督
- 标签空间固定为 `无害 / 有害`
- 当前不把病例解释文本作为训练目标

## 当前训练主线

- 模型：`Qwen3.5-9B`
- 任务：`renjiTrain` 二分类 SFT
- 后端：`transformers + peft + torch-npu`
- 设备：Ascend 910

当前真正使用的文件只有这几项：

- `setup_ascend_uv.sh`
- `run_qwen35_9b_original_16card.sh`
- `run_qwen35_9b_h10_nohint_14card.sh`
- `run_qwen35_9b_original_nohint_16card_8bstyle.sh`
- `run_qwen35_9b_h10_nohint_16card_8bstyle.sh`
- `run_qwen3_8b_pretrain_original_14card.sh`
- `run_qwen3_8b_pretrain_h10_nohint_8card.sh`
- `train_qwen35_9b_npu.sh`
- `train_qwen35_9b_npu.py`
- `train_qwen3_8b_pretrain_swift.sh`
- `config/qwen35_9b_renji_label.env`
- `config/qwen35_9b_renji_label_harmful10pct_nohint.env`
- `config/qwen3_8b_pretrain_renji_swift_14card.env`
- `config/qwen3_8b_pretrain_renji_swift_8card_harmful10pct_nohint.env`
- `filter_training_logs.py`

## 启动顺序

先准备环境：

```bash
./train/setup_ascend_uv.sh
./scripts/install_qwen35_9b.sh
```

再直接启动 16 卡训练：

```bash
./train/run_qwen35_9b_original_16card.sh
```

等价命令：

```bash
CONFIG_FILE=./train/config/qwen35_9b_renji_label.env \
./train/train_qwen35_9b_npu.sh
```

如果要启动 `Qwen3-8B base + pretrain adapter` 的 `renjiTrain` 14 卡 `swift sft`：

```bash
./train/run_qwen3_8b_pretrain_original_14card.sh
```

如果要启动去掉“初步判断”提示的 8 卡版本：

```bash
./train/run_qwen3_8b_pretrain_h10_nohint_8card.sh
```

如果要启动 `Qwen3.5-9B harmful10pct nohint` 的 14 卡版本：

```bash
./train/run_qwen35_9b_h10_nohint_14card.sh
```

如果要启动 `Qwen3.5-9B` 原始分布 `nohint` 的 16 卡 8B-style 版本：

```bash
./train/run_qwen35_9b_original_nohint_16card_8bstyle.sh
```

如果要启动 `Qwen3.5-9B harmful10pct nohint` 的 16 卡 8B-style 版本：

```bash
./train/run_qwen35_9b_h10_nohint_16card_8bstyle.sh
```

## 当前状态

- `Qwen3.5-9B renjiTrain` SFT 已完成
- 终点 checkpoint 是 `2391`
- 后续如果继续追最优点，优先回看 `1200/1400` 区间的评测结果
- 新增了一条 `Qwen3.5-9B harmful10pct nohint` 重训入口，默认读取 `data/splits/renji_uuid_train_90_harmful10pct_nohint.jsonl`

## 关于 `Qwen3-8B base + pretrain adapter`

这条线现在补了一条 `swift sft` 训练入口：

- `run_qwen3_8b_pretrain_14card.sh`
- `run_qwen3_8b_pretrain_8card_nohint.sh`
- `train_qwen3_8b_pretrain_swift.sh`
- `config/qwen3_8b_pretrain_renji_swift_14card.env`
- `config/qwen3_8b_pretrain_renji_swift_8card_harmful10pct_nohint.env`
- `../scripts/strip_initial_judgement_from_jsonl.py`

说明：

- 默认会先加载 `model/adapters/qwen3_8b_pretrain`，再继续做 `renjiTrain` SFT。
- `swift` 本地数据集入口不直接吃 `.jsonl.gz`，所以脚本会在首次启动时把 `data/renjiTrainLinchuangMianyi.jsonl.gz` 解压成 `data/renjiTrainLinchuangMianyi.jsonl`。
- 如果你已经手动准备好了未压缩 JSONL，可直接覆盖 `DATASET_PATH`。
- `nohint` 版本默认读取 `data/splits/renji_uuid_train_90_harmful10pct_nohint.jsonl`，它会去掉 prompt 里的 `初步判断为：...` assistant 历史。

评测入口仍然在：

- [`../infer/README.md`](../infer/README.md)
- [`../infer/config/qwen3_8b_pretrain_eval.env`](../infer/config/qwen3_8b_pretrain_eval.env)

## 兼容说明

- 旧脚本名仍然保留，避免打断历史记录和运行中的会话
- 新文档统一使用规范别名脚本名
- 规范别名和旧脚本是一层薄包装，行为完全一致
