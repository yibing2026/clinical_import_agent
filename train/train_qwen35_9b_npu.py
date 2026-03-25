#!/usr/bin/env python3

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import random
import sys
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch


def prepend_pythonpath_from_env(var_name: str) -> None:
    raw_value = os.environ.get(var_name, "").strip()
    if not raw_value:
        return
    for entry in reversed(raw_value.split(os.pathsep)):
        candidate = entry.strip()
        if candidate and candidate not in sys.path:
            sys.path.insert(0, candidate)


prepend_pythonpath_from_env("TRANSFORMERS_OVERLAY_PATH")
prepend_pythonpath_from_env("PYTHONPATH_PREPEND")

from transformers import (
    AutoConfig,
    AutoTokenizer,
    Qwen3_5ForConditionalGeneration,
    Trainer,
    TrainingArguments,
)

from train.qwen35_formats import build_prompt_and_target

ROOT_DIR = Path(__file__).resolve().parent.parent


def import_peft_symbols():
    try:
        from peft import LoraConfig, TaskType, get_peft_model

        return LoraConfig, TaskType, get_peft_model
    except ModuleNotFoundError:
        fallback_site_packages = os.environ.get("PEFT_FALLBACK_SITE_PACKAGES", "").strip()
        if fallback_site_packages and fallback_site_packages not in sys.path:
            sys.path.append(fallback_site_packages)
            from peft import LoraConfig, TaskType, get_peft_model

            return LoraConfig, TaskType, get_peft_model
        raise


LoraConfig, TaskType, get_peft_model = import_peft_symbols()


def configure_warning_filters() -> None:
    warnings.filterwarnings(
        "ignore",
        message=r".*owner does not match the current owner.*",
        category=UserWarning,
    )
    warnings.filterwarnings(
        "ignore",
        message=r".*`use_cache=True` is incompatible with gradient checkpointing.*",
        category=UserWarning,
    )
    warnings.filterwarnings(
        "ignore",
        message=r".*Cannot create tensor with interal format while allow_internel_format=False.*",
        category=UserWarning,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fine-tune Qwen3.5-9B with PEFT on Ascend 910."
    )
    parser.add_argument("--model-path", type=Path, required=True)
    parser.add_argument("--dataset-path", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--max-length", type=int, default=1024)
    parser.add_argument("--num-train-epochs", type=float, default=3)
    parser.add_argument("--max-steps", type=int, default=-1)
    parser.add_argument("--per-device-train-batch-size", type=int, default=1)
    parser.add_argument("--gradient-accumulation-steps", type=int, default=8)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--weight-decay", type=float, default=0.0)
    parser.add_argument("--warmup-ratio", type=float, default=0.03)
    parser.add_argument("--lr-scheduler-type", type=str, default="cosine")
    parser.add_argument("--torch-dtype", type=str, default="float16")
    parser.add_argument("--attn-implementation", type=str, default="eager")
    parser.add_argument(
        "--gradient-checkpointing", action=argparse.BooleanOptionalAction, default=True
    )
    parser.add_argument("--dataloader-num-workers", type=int, default=0)
    parser.add_argument("--save-steps", type=int, default=100)
    parser.add_argument("--save-total-limit", type=int, default=2)
    parser.add_argument("--logging-steps", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-samples", type=int, default=0)
    parser.add_argument("--lora-rank", type=int, default=8)
    parser.add_argument("--lora-alpha", type=int, default=16)
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument(
        "--lora-target-modules",
        type=str,
        default="q_proj,k_proj,v_proj,o_proj,in_proj_qkv,in_proj_a,in_proj_b,in_proj_z,out_proj,gate_proj,up_proj,down_proj",
    )
    parser.add_argument("--resume-from-checkpoint", type=str, default=None)
    parser.add_argument(
        "--supervision-mode",
        type=str,
        choices=("label_only", "analysis_label"),
        default="label_only",
    )
    return parser.parse_args()


def set_seed(seed: int) -> None:
    random.seed(seed)
    torch.manual_seed(seed)
    if hasattr(torch, "npu") and torch.npu.is_available():
        torch.npu.manual_seed_all(seed)


def get_dtype(dtype_name: str) -> torch.dtype:
    mapping = {
        "float32": torch.float32,
        "float16": torch.float16,
        "bfloat16": torch.bfloat16,
    }
    if dtype_name not in mapping:
        raise ValueError(f"Unsupported torch dtype: {dtype_name}")
    return mapping[dtype_name]


def batch_to_lists(batch: dict[str, Any]) -> dict[str, list[int]]:
    normalized: dict[str, list[int]] = {}
    for key, value in batch.items():
        if isinstance(value, list) and value and isinstance(value[0], list):
            normalized[key] = list(value[0])
        else:
            normalized[key] = list(value)
    return normalized


def truncate_example(
    example: dict[str, list[int]], max_length: int
) -> dict[str, list[int]]:
    if len(example["input_ids"]) <= max_length:
        return example
    start = len(example["input_ids"]) - max_length
    return {key: value[start:] for key, value in example.items()}


def parse_text_to_messages(text: str) -> list[dict[str, str]]:
    """Parse text format with System:/User:/Assistant: sections into messages list."""
    messages = []
    # Split by double newline to get sections
    sections = text.strip().split("\n\n")
    for section in sections:
        if section.startswith("System:"):
            role = "system"
            content = section[len("System:") :].strip()
        elif section.startswith("User:"):
            role = "user"
            content = section[len("User:") :].strip()
        elif section.startswith("Assistant:"):
            role = "assistant"
            content = section[len("Assistant:") :].strip()
        else:
            # Skip unrecognized sections
            continue
        messages.append({"role": role, "content": content})
    return messages


def build_features(
    processor: Any, record: dict[str, Any], max_length: int
) -> dict[str, Any] | None:
    # Handle both formats: existing "messages" field or "text" field to be parsed
    if "messages" in record:
        messages = record["messages"]
    elif "text" in record:
        messages = parse_text_to_messages(record["text"])
    else:
        # Neither format found
        return None

    if not messages or messages[-1]["role"] != "assistant":
        return None

    prompt_messages, target_text = build_prompt_and_target(
        messages, supervision_mode=record["supervision_mode"]
    )
    if not target_text:
        return None
    full_messages = [
        *prompt_messages,
        {"role": "assistant", "content": [{"type": "text", "text": target_text}]},
    ]

    prompt_batch = processor.apply_chat_template(
        prompt_messages,
        tokenize=True,
        add_generation_prompt=True,
        return_dict=True,
    )
    full_batch = processor.apply_chat_template(
        full_messages,
        tokenize=True,
        add_generation_prompt=False,
        return_dict=True,
    )

    prompt_tokens = batch_to_lists(prompt_batch)
    full_tokens = batch_to_lists(full_batch)
    input_ids = full_tokens["input_ids"]
    labels = input_ids.copy()
    prompt_len = len(prompt_tokens["input_ids"])
    labels[:prompt_len] = [-100] * prompt_len

    features: dict[str, list[int]] = {
        "input_ids": input_ids,
        "attention_mask": full_tokens["attention_mask"],
        "labels": labels,
    }
    if "mm_token_type_ids" in full_tokens:
        features["mm_token_type_ids"] = full_tokens["mm_token_type_ids"]

    features = truncate_example(features, max_length=max_length)
    if not any(label != -100 for label in features["labels"]):
        return None

    return {
        **features,
        "uuid": record.get("UUID"),
        "target": target_text,
    }


def open_text_dataset(dataset_path: Path):
    if dataset_path.suffix == ".gz":
        return gzip.open(dataset_path, "rt", encoding="utf-8")
    return dataset_path.open("r", encoding="utf-8")


def record_is_usable(record: dict[str, Any], supervision_mode: str) -> bool:
    if "messages" in record:
        messages = record["messages"]
    elif "text" in record:
        messages = parse_text_to_messages(record["text"])
    else:
        return False

    if not messages or messages[-1].get("role") != "assistant":
        return False

    _, target_text = build_prompt_and_target(
        messages, supervision_mode=supervision_mode
    )
    return bool(target_text)


class JsonlSupervisedDataset(torch.utils.data.Dataset):
    def __init__(
        self,
        dataset_path: Path,
        processor: Any,
        max_length: int,
        max_samples: int,
        supervision_mode: str,
    ) -> None:
        self.dataset_path = dataset_path
        self.processor = processor
        self.max_length = max_length
        self.supervision_mode = supervision_mode
        self.offsets: list[int] = []
        self._dataset_file = None
        skipped = 0

        with open_text_dataset(dataset_path) as f:
            while True:
                offset = f.tell()
                line = f.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    skipped += 1
                    continue
                if not record_is_usable(record, supervision_mode=supervision_mode):
                    skipped += 1
                    continue
                self.offsets.append(offset)
                if max_samples > 0 and len(self.offsets) >= max_samples:
                    break

        if not self.offsets:
            raise ValueError(f"No usable samples found in {dataset_path}")

        self.skipped = skipped

    def __len__(self) -> int:
        return len(self.offsets)

    def __getstate__(self) -> dict[str, Any]:
        state = self.__dict__.copy()
        state["_dataset_file"] = None
        return state

    def _get_dataset_file(self):
        if self._dataset_file is None or self._dataset_file.closed:
            self._dataset_file = open_text_dataset(self.dataset_path)
        return self._dataset_file

    def __getitem__(self, index: int) -> dict[str, Any]:
        dataset_file = self._get_dataset_file()
        dataset_file.seek(self.offsets[index])
        line = dataset_file.readline()
        if not line:
            raise IndexError(
                f"Failed to read sample {index} from dataset {self.dataset_path}"
            )
        record = json.loads(line)
        record["supervision_mode"] = self.supervision_mode
        item = build_features(
            processor=self.processor, record=record, max_length=self.max_length
        )
        if item is None:
            raise ValueError(
                f"Indexed sample {index} in {self.dataset_path} is no longer usable"
            )
        return {
            key: value
            for key, value in item.items()
            if key in {"input_ids", "attention_mask", "mm_token_type_ids", "labels"}
        }

    def __del__(self) -> None:
        if self._dataset_file is not None and not self._dataset_file.closed:
            self._dataset_file.close()


@dataclass
class SupervisedDataCollator:
    pad_token_id: int

    def __call__(self, features: list[dict[str, Any]]) -> dict[str, torch.Tensor]:
        max_len = max(len(feature["input_ids"]) for feature in features)
        batch: dict[str, list[list[int]]] = {
            "input_ids": [],
            "attention_mask": [],
            "labels": [],
        }
        has_mm_tokens = any("mm_token_type_ids" in feature for feature in features)
        if has_mm_tokens:
            batch["mm_token_type_ids"] = []

        for feature in features:
            pad_len = max_len - len(feature["input_ids"])
            batch["input_ids"].append(
                feature["input_ids"] + [self.pad_token_id] * pad_len
            )
            batch["attention_mask"].append(feature["attention_mask"] + [0] * pad_len)
            batch["labels"].append(feature["labels"] + [-100] * pad_len)
            if has_mm_tokens:
                mm_ids = feature.get(
                    "mm_token_type_ids", [0] * len(feature["input_ids"])
                )
                batch["mm_token_type_ids"].append(mm_ids + [0] * pad_len)

        return {
            key: torch.tensor(value, dtype=torch.long) for key, value in batch.items()
        }


def setup_npu_device() -> None:
    if not hasattr(torch, "npu") or not torch.npu.is_available():
        return
    local_rank = int(os.environ.get("LOCAL_RANK", "-1"))
    device_id = local_rank if local_rank >= 0 else 0
    torch.npu.set_device(device_id)


def build_lora_model(
    args: argparse.Namespace, model: Qwen3_5ForConditionalGeneration
) -> Qwen3_5ForConditionalGeneration:
    target_modules = [
        item.strip() for item in args.lora_target_modules.split(",") if item.strip()
    ]
    config = LoraConfig(
        task_type=TaskType.CAUSAL_LM,
        inference_mode=False,
        r=args.lora_rank,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
        target_modules=target_modules,
        bias="none",
    )
    peft_model = get_peft_model(model, config)
    peft_model.print_trainable_parameters()
    return peft_model


def dump_run_metadata(
    args: argparse.Namespace, dataset: JsonlSupervisedDataset, output_dir: Path
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    metadata = {
        "model_path": str(args.model_path),
        "dataset_path": str(args.dataset_path),
        "num_samples": len(dataset),
        "skipped_samples": dataset.skipped,
        "max_length": args.max_length,
        "torch_dtype": args.torch_dtype,
        "attn_implementation": args.attn_implementation,
        "gradient_checkpointing": args.gradient_checkpointing,
        "per_device_train_batch_size": args.per_device_train_batch_size,
        "gradient_accumulation_steps": args.gradient_accumulation_steps,
        "learning_rate": args.learning_rate,
        "supervision_mode": args.supervision_mode,
        "lora_rank": args.lora_rank,
        "lora_alpha": args.lora_alpha,
        "lora_dropout": args.lora_dropout,
        "lora_target_modules": args.lora_target_modules,
    }
    (output_dir / "run_config.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def compute_total_train_steps(args: argparse.Namespace, dataset_size: int) -> int:
    if args.max_steps > 0:
        return args.max_steps
    world_size = max(1, int(os.environ.get("WORLD_SIZE", "1")))
    effective_batch = max(
        1,
        args.per_device_train_batch_size
        * args.gradient_accumulation_steps
        * world_size,
    )
    steps_per_epoch = math.ceil(dataset_size / effective_batch)
    return max(1, math.ceil(steps_per_epoch * args.num_train_epochs))


def main() -> int:
    configure_warning_filters()
    args = parse_args()
    set_seed(args.seed)
    setup_npu_device()

    args.output_dir.mkdir(parents=True, exist_ok=True)

    tokenizer = AutoTokenizer.from_pretrained(
        str(args.model_path), trust_remote_code=True
    )
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    dataset = JsonlSupervisedDataset(
        dataset_path=args.dataset_path,
        processor=tokenizer,
        max_length=args.max_length,
        max_samples=args.max_samples,
        supervision_mode=args.supervision_mode,
    )
    dump_run_metadata(args=args, dataset=dataset, output_dir=args.output_dir)

    dtype = get_dtype(args.torch_dtype)
    config = AutoConfig.from_pretrained(str(args.model_path), trust_remote_code=True)
    model = Qwen3_5ForConditionalGeneration.from_pretrained(
        str(args.model_path),
        config=config,
        trust_remote_code=True,
        torch_dtype=dtype,
        attn_implementation=args.attn_implementation,
    )
    model.config.use_cache = False
    if hasattr(model, "language_model") and hasattr(model.language_model, "config"):
        model.language_model.config.use_cache = False
    if hasattr(model.config, "text_config") and hasattr(model.config.text_config, "use_cache"):
        model.config.text_config.use_cache = False

    if args.gradient_checkpointing and hasattr(model, "gradient_checkpointing_enable"):
        model.gradient_checkpointing_enable()
        if hasattr(model, "enable_input_require_grads"):
            model.enable_input_require_grads()

    model = build_lora_model(args=args, model=model)

    world_size = int(os.environ.get("WORLD_SIZE", "1"))
    total_train_steps = compute_total_train_steps(args=args, dataset_size=len(dataset))
    warmup_steps = math.floor(total_train_steps * args.warmup_ratio)
    training_args = TrainingArguments(
        output_dir=str(args.output_dir),
        num_train_epochs=args.num_train_epochs,
        max_steps=args.max_steps,
        per_device_train_batch_size=args.per_device_train_batch_size,
        gradient_accumulation_steps=args.gradient_accumulation_steps,
        learning_rate=args.learning_rate,
        weight_decay=args.weight_decay,
        warmup_steps=warmup_steps,
        lr_scheduler_type=args.lr_scheduler_type,
        logging_steps=args.logging_steps,
        save_steps=args.save_steps,
        save_total_limit=args.save_total_limit,
        dataloader_num_workers=args.dataloader_num_workers,
        gradient_checkpointing=args.gradient_checkpointing,
        use_cache=False,
        remove_unused_columns=False,
        report_to="none",
        ddp_find_unused_parameters=False if world_size > 1 else None,
        seed=args.seed,
        fp16=args.torch_dtype == "float16",
        bf16=args.torch_dtype == "bfloat16",
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=dataset,
        data_collator=SupervisedDataCollator(pad_token_id=tokenizer.pad_token_id),
    )

    trainer.train(resume_from_checkpoint=args.resume_from_checkpoint)
    trainer.save_model()
    trainer.save_state()
    tokenizer.save_pretrained(args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
