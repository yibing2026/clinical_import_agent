#!/usr/bin/env python3
"""GMU mNGS 病原推理脚本 — pretrain-only 基线

加载 Qwen3-8B + pretrain LoRA adapter（无 GMU SFT），
在 sft_test.jsonl 上批量推理，输出格式与 gmu_eval.py 兼容。

用法（服务器）：
    cd /data/PMAID/zhaoym/project/PMAID
    ASCEND_RT_VISIBLE_DEVICES=0 .venv/bin/python3 \
        Hospitals/GMU/eval/infer_gmu_pretrain_only.py [--max N]
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

# ── 路径配置 ───────────────────────────────────────────────────────────────────
ROOT_DIR     = Path("/data/PMAID/zhaoym/project/PMAID")
MODEL_PATH   = ROOT_DIR / "model" / "Qwen3-8B"
ADAPTER_PATH = ROOT_DIR / "model" / "adapters" / "qwen3_8b_pretrain"

GMU_DIR      = ROOT_DIR / "Hospitals" / "GMU"
TEST_FILE    = GMU_DIR / "data" / "process" / "sft_test.jsonl"
OUTPUT_DIR   = GMU_DIR / "output"

# ── 推理配置（对齐 v2 参数）──────────────────────────────────────────────────
MAX_INPUT_TOKENS = 6144   # 超长截断，与 v2 SFT 推理一致
MAX_NEW_TOKENS   = 256
TORCH_DTYPE      = torch.float16


def get_device() -> str:
    if hasattr(torch, "npu") and torch.npu.is_available():
        return "npu:0"
    if torch.cuda.is_available():
        return "cuda:0"
    return "cpu"


def load_model(device: str):
    dtype = TORCH_DTYPE
    print(f"[1/2] Loading base model from {MODEL_PATH} ...")
    tokenizer = AutoTokenizer.from_pretrained(str(MODEL_PATH), trust_remote_code=True)
    model = AutoModelForCausalLM.from_pretrained(
        str(MODEL_PATH),
        trust_remote_code=True,
        torch_dtype=dtype,
        attn_implementation="eager",
        device_map={"": device},
        low_cpu_mem_usage=True,
    )
    print(f"[2/2] Loading LoRA adapter from {ADAPTER_PATH} ...")
    model = PeftModel.from_pretrained(
        model, str(ADAPTER_PATH),
        torch_device=device, low_cpu_mem_usage=True,
    )
    model.eval()
    print("Model ready.\n")
    return tokenizer, model


DIRECT_OUTPUT_SUFFIX = (
    "\n\n请直接按照系统提示中的格式输出【责任病原】，"
    "不要输出分析过程、思考过程或额外解释。"
)


def infer_one(tokenizer, model, messages: list[dict], device: str) -> str:
    """Apply chat template and generate; returns decoded prediction string."""
    # 在 user 消息末尾追加直接输出指令，帮助 pretrain-only 模型遵守格式
    forced_messages = list(messages)
    if forced_messages and forced_messages[-1]["role"] == "user":
        forced_messages[-1] = dict(forced_messages[-1])
        forced_messages[-1]["content"] = (
            forced_messages[-1]["content"] + DIRECT_OUTPUT_SUFFIX
        )

    text = tokenizer.apply_chat_template(
        forced_messages,
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,   # 关闭 <think>，直接输出，与 SFT 推理一致
    )
    inputs = tokenizer(
        text,
        return_tensors="pt",
        truncation=True,
        max_length=MAX_INPUT_TOKENS,
    ).to(device)

    with torch.no_grad():
        output_ids = model.generate(
            **inputs,
            max_new_tokens=MAX_NEW_TOKENS,
            do_sample=False,          # greedy，评估用
            pad_token_id=tokenizer.eos_token_id,
        )

    new_tokens = output_ids[0][inputs["input_ids"].shape[1]:]
    return tokenizer.decode(new_tokens, skip_special_tokens=True).strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max", type=int, default=0,
                        help="最多推理 N 条（0 = 全量 857 条）")
    args = parser.parse_args()

    # ── 读取测试集 ──────────────────────────────────────────────────────────────
    records = [json.loads(line) for line in TEST_FILE.open(encoding="utf-8")]
    if args.max > 0:
        records = records[:args.max]
    print(f"Test set: {len(records)} records ({TEST_FILE.name})")

    # ── 加载模型 ────────────────────────────────────────────────────────────────
    device = get_device()
    print(f"Device: {device}")
    tokenizer, model = load_model(device)

    # ── 批量推理 ────────────────────────────────────────────────────────────────
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = OUTPUT_DIR / f"predictions_pretrain_only_{ts}.jsonl"

    skipped = 0
    with out_path.open("w", encoding="utf-8") as fout:
        for i, rec in enumerate(records):
            # messages[:2] = system + user，去掉 assistant（gold label）
            messages = rec["messages"][:2]
            meta = rec.get("_meta", {})

            try:
                pred = infer_one(tokenizer, model, messages, device)
            except Exception as e:
                print(f"  [WARN] record {i} failed: {e}")
                pred = ""
                skipped += 1

            fout.write(json.dumps(
                {"prediction": pred, "_meta": meta},
                ensure_ascii=False,
            ) + "\n")

            if (i + 1) % 50 == 0 or (i + 1) == len(records):
                print(f"  {i+1}/{len(records)}", flush=True)

    print(f"\n推理完成。skipped={skipped}  输出: {out_path}")
    print(
        "\n评估命令：\n"
        f"  .venv/bin/python3 Hospitals/GMU/data/process/gmu_eval.py \\\n"
        f"    --mode eval --pred {out_path}"
    )


if __name__ == "__main__":
    main()
