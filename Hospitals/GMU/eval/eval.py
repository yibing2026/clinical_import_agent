#!/usr/bin/env python3
"""
GMU mNGS SFT 评测脚本
======================
从 infer.py 的输出中解析模型预测，对比数据集金标准，计算多项指标。

用法:
  python eval/eval.py predictions.jsonl          # 评测 + 打印
  python eval/eval.py predictions.jsonl --json report.json  # 同时保存 JSON

金标准来源: predictions.jsonl 内每条记录的 dna_pathogens / rna_pathogens 字段
  （由 infer.py 在推理时从数据集直接写入，无需额外读数据集文件）

模型输出格式:
  DNA责任病原：病原A（N条）、病原B（M条）
  RNA责任病原：病原C（K条）
  或 "DNA责任病原：未检出责任病原"
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path


# ─────────────────────────────────────────────────────────────────────────────
# 解析模型输出文本
# ─────────────────────────────────────────────────────────────────────────────

_NEG_PATTERNS = re.compile(
    r"未检出|没有检出|阴性|未发现|未见|not.detected|negative",
    re.IGNORECASE,
)

_DNA_SECTION = re.compile(r"DNA责任病原[：:](.*?)(?=RNA责任病原[：:]|$)", re.DOTALL)
_RNA_SECTION = re.compile(r"RNA责任病原[：:](.*?)$", re.DOTALL)


def _parse_names_from_section(section: str) -> list[str]:
    """从"病原A（N条）、病原B"格式中提取病原名列表。"""
    if not section:
        return []
    section = section.strip()
    if _NEG_PATTERNS.search(section):
        return []
    # 去掉括号内的 reads 数字 "（N条）" 或 "(N)"
    section = re.sub(r"[（(]\d+[条]?[)）]", "", section)
    names = []
    for part in re.split(r"[、，,；;]+", section):
        name = part.strip().strip("[]「」【】").strip()
        if name and len(name) >= 2 and not re.fullmatch(r"\d+", name):
            names.append(name)
    return names


def parse_prediction(text: str) -> dict[str, list[str]]:
    """
    从模型输出文本提取 DNA 和 RNA 责任病原名称列表。
    返回: {"dna": [...], "rna": [...]}
    """
    dna_names: list[str] = []
    rna_names: list[str] = []

    m_dna = _DNA_SECTION.search(text)
    m_rna = _RNA_SECTION.search(text)

    if m_dna:
        dna_names = _parse_names_from_section(m_dna.group(1))
    elif text.strip() and not _NEG_PATTERNS.search(text):
        # 没有明确 DNA/RNA 标签时，整段视为 DNA 列表
        dna_names = _parse_names_from_section(text)

    if m_rna:
        rna_names = _parse_names_from_section(m_rna.group(1))

    return {"dna": dna_names, "rna": rna_names}


# ─────────────────────────────────────────────────────────────────────────────
# 指标计算
# ─────────────────────────────────────────────────────────────────────────────

def _get_genus_key(name: str) -> str:
    name = name.strip()
    if re.match(r"^[A-Za-z]", name):
        return name.split()[0].lower()
    return name[:4]


def _prf(tp: int, n_pred: int, n_true: int) -> dict[str, float]:
    p = tp / n_pred if n_pred else 0.0
    r = tp / n_true if n_true else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
    return {"precision": p, "recall": r, "f1": f1}


def sample_scores(pred_names: list[str], true_names: list[str]) -> dict[str, dict]:
    """计算单条样本的 exact 和 genus 级 P/R/F1。"""
    if not true_names and not pred_names:
        return {
            "exact": {"precision": 1.0, "recall": 1.0, "f1": 1.0},
            "genus": {"precision": 1.0, "recall": 1.0, "f1": 1.0},
        }
    if not true_names or not pred_names:
        return {
            "exact": {"precision": 0.0, "recall": 0.0, "f1": 0.0},
            "genus": {"precision": 0.0, "recall": 0.0, "f1": 0.0},
        }
    pred_set  = set(pred_names)
    true_set  = set(true_names)
    tp_exact  = len(pred_set & true_set)

    pred_gen  = set(_get_genus_key(n) for n in pred_names)
    true_gen  = set(_get_genus_key(n) for n in true_names)
    tp_genus  = len(pred_gen & true_gen)

    return {
        "exact": _prf(tp_exact, len(pred_set), len(true_set)),
        "genus": _prf(tp_genus, len(pred_gen), len(true_gen)),
    }


def _avg(vals: list[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


# ─────────────────────────────────────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────────────────────────────────────

def evaluate(predictions_path: str, output_json: str | None = None) -> dict:
    records = []
    with open(predictions_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    print(f"Loaded {len(records)} predictions from {predictions_path}")

    # ── 按条评测 ─────────────────────────────────────────────────────────────
    det_correct = det_total = 0      # 检出/未检出 二分类

    dna_exact_p = dna_exact_r = dna_exact_f1 = []
    dna_genus_p = dna_genus_r = dna_genus_f1 = []
    rna_exact_p = rna_exact_r = rna_exact_f1 = []
    rna_genus_p = rna_genus_r = rna_genus_f1 = []
    combined_exact_p = combined_exact_r = combined_exact_f1 = []
    combined_genus_p = combined_genus_r = combined_genus_f1 = []

    error_cases: list[dict] = []   # 记录 F1<0.5 的样本

    for rec in records:
        pred  = parse_prediction(rec.get("prediction", ""))
        t_dna = [p["name"] for p in rec.get("dna_pathogens", [])]
        t_rna = [p["name"] for p in rec.get("rna_pathogens", [])]
        true_neg = rec.get("is_negative", len(t_dna) == 0 and len(t_rna) == 0)

        # 检出准确率（只看 DNA，RNA 不确定是否送检）
        pred_has_pathogen = bool(pred["dna"] or pred["rna"])
        true_has_pathogen = not true_neg
        det_correct += int(pred_has_pathogen == true_has_pathogen)
        det_total   += 1

        # DNA 指标
        s_dna = sample_scores(pred["dna"], t_dna)
        dna_exact_p.append(s_dna["exact"]["precision"])
        dna_exact_r.append(s_dna["exact"]["recall"])
        dna_exact_f1.append(s_dna["exact"]["f1"])
        dna_genus_p.append(s_dna["genus"]["precision"])
        dna_genus_r.append(s_dna["genus"]["recall"])
        dna_genus_f1.append(s_dna["genus"]["f1"])

        # RNA 指标（仅在金标准有 RNA 病原时纳入）
        if t_rna or pred["rna"]:
            s_rna = sample_scores(pred["rna"], t_rna)
            rna_exact_p.append(s_rna["exact"]["precision"])
            rna_exact_r.append(s_rna["exact"]["recall"])
            rna_exact_f1.append(s_rna["exact"]["f1"])
            rna_genus_p.append(s_rna["genus"]["precision"])
            rna_genus_r.append(s_rna["genus"]["recall"])
            rna_genus_f1.append(s_rna["genus"]["f1"])

        # 合并 DNA+RNA 指标
        s_comb = sample_scores(pred["dna"] + pred["rna"], t_dna + t_rna)
        combined_exact_p.append(s_comb["exact"]["precision"])
        combined_exact_r.append(s_comb["exact"]["recall"])
        combined_exact_f1.append(s_comb["exact"]["f1"])
        combined_genus_p.append(s_comb["genus"]["precision"])
        combined_genus_r.append(s_comb["genus"]["recall"])
        combined_genus_f1.append(s_comb["genus"]["f1"])

        if s_comb["exact"]["f1"] < 0.5:
            error_cases.append({
                "id": rec.get("id"),
                "true_dna": t_dna,
                "true_rna": t_rna,
                "pred_dna": pred["dna"],
                "pred_rna": pred["rna"],
                "prediction": rec.get("prediction", "")[:200],
            })

    # ── 汇总 ─────────────────────────────────────────────────────────────────
    report = {
        "n_samples": len(records),
        "detection_accuracy": det_correct / det_total if det_total else 0.0,
        "dna": {
            "exact": {"precision": _avg(dna_exact_p), "recall": _avg(dna_exact_r), "f1": _avg(dna_exact_f1)},
            "genus": {"precision": _avg(dna_genus_p), "recall": _avg(dna_genus_r), "f1": _avg(dna_genus_f1)},
        },
        "rna": {
            "n_samples": len(rna_exact_f1),
            "exact": {"precision": _avg(rna_exact_p), "recall": _avg(rna_exact_r), "f1": _avg(rna_exact_f1)},
            "genus": {"precision": _avg(rna_genus_p), "recall": _avg(rna_genus_r), "f1": _avg(rna_genus_f1)},
        },
        "combined": {
            "exact": {"precision": _avg(combined_exact_p), "recall": _avg(combined_exact_r), "f1": _avg(combined_exact_f1)},
            "genus": {"precision": _avg(combined_genus_p), "recall": _avg(combined_genus_r), "f1": _avg(combined_genus_f1)},
        },
        "n_error_cases": len(error_cases),
    }

    # ── 打印 ─────────────────────────────────────────────────────────────────
    W = 55
    print("\n" + "=" * W)
    print(f" GMU SFT Evaluation  ({report['n_samples']} samples)")
    print("=" * W)
    print(f"\n  Detection Accuracy : {report['detection_accuracy']:.4f}  ({det_correct}/{det_total})")

    for section, label in [("dna", "DNA"), ("combined", "DNA+RNA combined")]:
        d = report[section]
        print(f"\n  [{label}] Exact Match")
        print(f"    P={d['exact']['precision']:.4f}  R={d['exact']['recall']:.4f}  F1={d['exact']['f1']:.4f}")
        print(f"  [{label}] Genus Level")
        print(f"    P={d['genus']['precision']:.4f}  R={d['genus']['recall']:.4f}  F1={d['genus']['f1']:.4f}")

    if rna_exact_f1:
        d = report["rna"]
        print(f"\n  [RNA] Exact Match  (n={d['n_samples']})")
        print(f"    P={d['exact']['precision']:.4f}  R={d['exact']['recall']:.4f}  F1={d['exact']['f1']:.4f}")
        print(f"  [RNA] Genus Level")
        print(f"    P={d['genus']['precision']:.4f}  R={d['genus']['recall']:.4f}  F1={d['genus']['f1']:.4f}")

    print(f"\n  Low-F1 error cases : {report['n_error_cases']} (<0.5 combined exact F1)")
    print("=" * W + "\n")

    # ── 可选 JSON 输出 ────────────────────────────────────────────────────────
    if output_json:
        report["error_cases"] = error_cases[:50]   # 最多保存 50 条便于人工审查
        Path(output_json).parent.mkdir(parents=True, exist_ok=True)
        with open(output_json, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"Report saved to {output_json}")

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="GMU SFT evaluation")
    parser.add_argument("predictions", help="Predictions JSONL from eval/infer.py")
    parser.add_argument("--json", dest="output_json", default=None,
                        help="Optional path to save JSON report")
    args = parser.parse_args()

    if not Path(args.predictions).exists():
        print(f"File not found: {args.predictions}", file=sys.stderr)
        return 1

    evaluate(args.predictions, output_json=args.output_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
