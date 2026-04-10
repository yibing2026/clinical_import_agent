#!/usr/bin/env python3
"""
GMU mNGS 责任病原预测 - 批量推理
=================================
用法:
  python eval/infer.py \
    --model  /path/to/Qwen3-8B \
    --adapter /path/to/checkpoint-NNN \
    --test_file /path/to/gmuSFT.test.jsonl[.gz] \
    --output  /path/to/output/predictions.jsonl \
    [--max_new_tokens 256] [--max_input_tokens 6000] [--device npu:0]

输出格式 (JSONL，每行一条):
  {
    "id": "<patient_id>_<report_year>",
    "patient_id": "...",
    "report_year": "...",
    "prediction": "<模型生成文本>",
    "dna_pathogens": [...],   # 来自数据集的金标准
    "rna_pathogens": [...],
    "is_negative": bool,
    "input_tokens": int,      # 实际输入 token 数
    "skipped": bool           # 是否因超长被跳过
  }
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys


def _load_jsonl(path: str) -> list[dict]:
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _build_prompt(tokenizer, messages: list[dict], prompt_suffix: str = "") -> str:
    """输入 messages 去掉 assistant 轮，生成推理 prompt（非思考模式）。"""
    inference_msgs = [m for m in messages if m["role"] != "assistant"]
    if prompt_suffix and inference_msgs and inference_msgs[-1]["role"] == "user":
        inference_msgs = list(inference_msgs)
        inference_msgs[-1] = dict(inference_msgs[-1])
        inference_msgs[-1]["content"] = inference_msgs[-1]["content"] + prompt_suffix
    try:
        return tokenizer.apply_chat_template(
            inference_msgs,
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
    except TypeError:
        return tokenizer.apply_chat_template(
            inference_msgs,
            tokenize=False,
            add_generation_prompt=True,
        )


def _strip_thinking_prefix(text: str) -> str:
    """裁掉模型有时会回显的非思考前缀。"""
    prefix = "<think>\n\n</think>\n\n"
    return text[len(prefix):] if text.startswith(prefix) else text


def _apply_min_reads(text: str, min_reads: int) -> str:
    """Filter out pathogens with reads < min_reads from structured prediction text.
    If all pathogens are removed, returns standard negative format."""
    if min_reads <= 0:
        return text

    import re
    # Same pattern as gmu_eval.py parse_output
    pat = re.compile(r'([^\n：、,，(（\s][^(（\n]*?)\s*[（(](\d+)[)）]')

    has_pathogen = False

    def _keep_or_drop(m):
        nonlocal has_pathogen
        if int(m.group(2)) >= min_reads:
            has_pathogen = True
            return m.group(0)
        return ''

    filtered = pat.sub(_keep_or_drop, text)

    if not has_pathogen:
        return '【责任病原】\n阴性'

    # Clean up separator artifacts from removed entries
    filtered = re.sub(r'(：)\s*[、，,]+', r'\1', filtered)
    filtered = re.sub(r'[、，,]\s*[、，,]+', '、', filtered)
    filtered = re.sub(r'[、，,]+[ \t]*$', '', filtered, flags=re.MULTILINE)
    # Empty category → 无
    filtered = re.sub(
        r'(细菌|真菌|病毒|寄生虫|其他)：[ \t]*(?=\n|$)',
        r'\1：无', filtered, flags=re.MULTILINE
    )
    return filtered


def main() -> int:
    parser = argparse.ArgumentParser(description="GMU SFT batch inference")
    parser.add_argument("--model", required=True, help="Qwen3-8B base model path")
    parser.add_argument("--adapter", required=True, help="LoRA adapter path (checkpoint dir)")
    parser.add_argument("--test_file", required=True, help="Test JSONL or JSONL.GZ")
    parser.add_argument("--output", required=True, help="Output predictions JSONL path")
    parser.add_argument("--max_new_tokens", type=int, default=256)
    parser.add_argument("--max_input_tokens", type=int, default=6000,
                        help="Skip samples whose tokenized input exceeds this length (default 6000)")
    parser.add_argument("--min_reads", type=int, default=0,
                        help="Filter out predicted pathogens with reads < this threshold (0=disabled)")
    parser.add_argument("--device", default="", help="Explicit device, e.g. npu:0 (auto-detected if empty)")
    parser.add_argument("--prompt_suffix", default="", help="Append text to each user message (for zero-shot probing)")
    args = parser.parse_args()

    # ── 设备选择 ─────────────────────────────────────────────────────────────
    if args.device:
        device = args.device
    else:
        try:
            import torch_npu  # noqa: F401
            import torch
            device = "npu:0" if torch.npu.is_available() else "cpu"
        except ImportError:
            import torch
            device = "cuda:0" if torch.cuda.is_available() else "cpu"

    import torch
    print(f"[infer] device = {device}", flush=True)

    # ── 加载 tokenizer + 模型 ────────────────────────────────────────────────
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import PeftModel

    print("[infer] Loading tokenizer ...", flush=True)
    tokenizer = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)

    print("[infer] Loading base model ...", flush=True)
    base = AutoModelForCausalLM.from_pretrained(
        args.model,
        trust_remote_code=True,
        torch_dtype=torch.float16,
        device_map={"": device},
        low_cpu_mem_usage=True,
    )

    print(f"[infer] Loading LoRA adapter: {args.adapter}", flush=True)
    model = PeftModel.from_pretrained(base, args.adapter)
    model.eval()
    print("[infer] Model ready.", flush=True)

    # ── 加载测试数据 ─────────────────────────────────────────────────────────
    samples = _load_jsonl(args.test_file)
    print(f"[infer] Loaded {len(samples)} samples from {args.test_file}", flush=True)
    print(f"[infer] max_input_tokens={args.max_input_tokens}, max_new_tokens={args.max_new_tokens}", flush=True)

    # ── 推理 ─────────────────────────────────────────────────────────────────
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    n_written = 0
    n_skipped = 0

    eos_ids = [tokenizer.eos_token_id]
    im_end_id = tokenizer.convert_tokens_to_ids("<|im_end|>")
    if im_end_id is not None and im_end_id != tokenizer.unk_token_id:
        eos_ids.append(im_end_id)

    with open(args.output, "w", encoding="utf-8") as out_f:
        for i, sample in enumerate(samples):
            pid = sample.get("patient_id", f"unk_{i}")
            yr  = sample.get("report_year", "")
            sid = f"{pid}_{yr}" if yr else str(pid)

            if i == 0 or (i + 1) % 50 == 0:
                print(f"[infer] [{i+1}/{len(samples)}] {sid}  (written={n_written}, skipped={n_skipped})", flush=True)

            prompt = _build_prompt(tokenizer, sample["messages"], args.prompt_suffix)
            input_ids = tokenizer.encode(prompt, return_tensors="pt")
            n_input = input_ids.shape[-1]

            # 超长样本直接跳过，记录 skipped=True
            if n_input > args.max_input_tokens:
                print(f"[infer] SKIP {sid}: input_tokens={n_input} > {args.max_input_tokens}", flush=True)
                record = {
                    "id":           sid,
                    "patient_id":   pid,
                    "report_year":  yr,
                    "prediction":   "",
                    "dna_pathogens": sample.get("dna_pathogens", []),
                    "rna_pathogens": sample.get("rna_pathogens", []),
                    "is_negative":  sample.get("is_negative", False),
                    "input_tokens": n_input,
                    "skipped":      True,
                }
                out_f.write(json.dumps(record, ensure_ascii=False) + "\n")
                out_f.flush()
                n_skipped += 1
                n_written += 1
                continue

            inputs = input_ids.to(device)

            with torch.no_grad():
                out = model.generate(
                    inputs,
                    attention_mask=torch.ones_like(inputs),
                    max_new_tokens=args.max_new_tokens,
                    do_sample=False,
                    eos_token_id=eos_ids,
                    pad_token_id=tokenizer.eos_token_id,
                )

            pred_text = tokenizer.decode(
                out[0][n_input:],
                skip_special_tokens=True,
            ).strip()
            pred_text = _strip_thinking_prefix(pred_text)
            pred_text = _apply_min_reads(pred_text, args.min_reads)

            record = {
                "id":           sid,
                "patient_id":   pid,
                "report_year":  yr,
                "prediction":   pred_text,
                "dna_pathogens": sample.get("dna_pathogens", []),
                "rna_pathogens": sample.get("rna_pathogens", []),
                "is_negative":  sample.get("is_negative", False),
                "input_tokens": n_input,
                "skipped":      False,
            }
            out_f.write(json.dumps(record, ensure_ascii=False) + "\n")
            out_f.flush()
            n_written += 1

    print(f"[infer] Done. {n_written} written ({n_skipped} skipped) -> {args.output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
