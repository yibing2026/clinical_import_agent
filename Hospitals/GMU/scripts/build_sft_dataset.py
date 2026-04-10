#!/usr/bin/env python3
"""
GMU mNGS 责任病原预测 SFT 数据集构建脚本
=====================================
任务定义：
  输入 - 临床背景 + mNGS检测结果（仅客观检测特征，无算法标签）
  输出 - 责任病原列表（金标准来自 mngs_report.dna_summary / rna_summary）

关联键：(patient_id, report_year)

禁止进入输入的字段：
  CRR, BSD-conclusion, Detection Situation, SD-level,
  BSD-Freq-mean-max-min, FoldChange(BSD), source_filename

标签泄露字段（绝对不可作为输入）：
  dna_summary, rna_summary（来自mngs_report，这是金标准本身）
  dna_result, rna_result（来自sample.csv，含病原名）
"""

import csv
import gzip
import json
import re
import argparse
import random
from collections import defaultdict
from pathlib import Path

# ─────────────────────────────────────────────
# 路径配置（此脚本位于 Hospitals/GMU/scripts/）
# ─────────────────────────────────────────────
SCRIPT_DIR = Path(__file__).resolve().parent          # Hospitals/GMU/scripts/
GMU_DIR    = SCRIPT_DIR.parent                         # Hospitals/GMU/
ORIGIN     = GMU_DIR / "data/origin"
OUT_DIR    = GMU_DIR / "data/process"

REPORT_CSV = ORIGIN / "mngs_report.csv"
RESULT_CSV = ORIGIN / "mngs_result.csv"

OUT_TRAIN = OUT_DIR / "gmuSFT.train.jsonl.gz"
OUT_TEST  = OUT_DIR / "gmuSFT.test.jsonl.gz"
OUT_STATS = OUT_DIR / "gmuSFT.stats.json"

# ─────────────────────────────────────────────
# 输入字段白名单（mngs_result），严格排除算法标签
# ─────────────────────────────────────────────
RESULT_INPUT_FIELDS = [
    "Kingdom",
    "Gram",
    "Genus Latin Name",
    "Genus Chinese Name",
    "Genus reads",
    "Genus normalization reads",
    "Genus Relative Abundance",
    "Ranking of Genus",
    "Species Latin Name",
    "Species Chinese Name",
    "Species reads",
    "Species normalization reads",
    "Species Relative Abundance",
    "Coverage(ratio)",
    "Depth",
    "Identity",
]

SAMPLE_QC_FIELDS = [
    "Sample Type",
    "Raw Reads",
    "No Host Rate",
    "Micro Clean Ratio",
    "Form QC",
]

SYSTEM_PROMPT = (
    "你是一名经验丰富的感染科医生，正在分析患者的宏基因组二代测序（mNGS）检测报告。"
    "你的任务是：根据患者的临床信息和mNGS检测到的病原体数据，"
    "判断哪些病原体最可能是本次感染的责任病原，给出你的判断和理由。\n"
    "注意：mNGS会检出大量背景微生物，需结合reads数量、相对丰度、覆盖度、"
    "样本类型、临床表现等综合判断，区分真正的责任病原与定植菌/污染菌/背景菌。"
)

# ─────────────────────────────────────────────
# dna_summary / rna_summary 解析器
# ─────────────────────────────────────────────

def _clean_text(s: str) -> str:
    """Normalize whitespace; fix mid-word line breaks e.g. '细\n菌：'"""
    s = s.replace('\u3000', ' ').replace('\xa0', ' ')
    s = re.sub(r'([细真病寄])\s*\n\s*([菌毒虫])', r'\1\2', s)
    s = re.sub(r'\s+', ' ', s)
    return s.strip()


def _parse_inline(s: str) -> list:
    """
    Parse old-style inline format. Examples:
      人疱疹病毒4型(EB病毒)(254)
      肺炎克雷伯氏菌(1)
      铜绿假单胞菌 30条、大肠埃希菌 9条
      惠普尔养障体-324
    Returns list of {"name": str, "reads": int|None}
    """
    results = []
    for part in re.split(r'[、，,；;]', s):
        part = part.strip()
        if not part:
            continue
        # name(alias)(reads)  e.g. 人疱疹病毒4型(EB病毒)(254)
        m = re.match(r'^(.+?)\s*[（(]\d+[)）]\s*$', part)
        if m:
            reads_m = re.search(r'[（(](\d+)[)）]\s*$', part)
            reads = int(reads_m.group(1)) if reads_m else None
            name  = re.sub(r'\s*[（(]\d+[)）]\s*$', '', part).strip()
            results.append({"name": name, "reads": reads})
            continue
        # name reads条  e.g. 肺炎克雷伯菌 30条
        m = re.match(r'^(.+?)\s*(\d+)\s*条', part)
        if m:
            results.append({"name": m.group(1).strip(), "reads": int(m.group(2))})
            continue
        # name-reads  e.g. 惠普尔养障体-324
        m = re.match(r'^(.+?)-(\d+)\s*$', part)
        if m:
            results.append({"name": m.group(1).strip(), "reads": int(m.group(2))})
            continue
        # bare name
        if len(part) > 1 and not re.match(r'^\d+$', part):
            results.append({"name": part, "reads": None})
    return results


def _parse_structured(s: str) -> list:
    """
    Parse structured multi-kingdom format:
      细  菌：鲍曼不动杆菌 9条（请结合临床考虑），检出人体常见定植菌
      真  菌：白色念珠菌 7233条
      病  毒：人类疱疹病毒4型(EBV) 1752条、人类疱疹病毒7型 16条
      寄生虫：未检出疑似病原体
    """
    results = []
    for section in re.split(r'(?:细\s*菌|真\s*菌|病\s*毒|寄生虫)\s*[：:]', s)[1:]:
        section = re.sub(r'（请结合临床考虑）|（具体见疑似微生态列表）', '', section)
        section = re.sub(r'检\s*出人体常见定植菌[^、，；\n]*', '', section)
        section = re.sub(r'未检出疑似病原体.*', '', section)
        section = re.sub(r'，以及.*', '', section)
        section = section.strip().rstrip('，,；;')
        if section:
            results.extend(_parse_inline(section))
    # 兜底：过滤解析后残留的噪音条目
    return [p for p in results
            if '定植菌' not in p['name'] and len(p['name'].strip()) > 1]


def parse_summary(s: str) -> list:
    """
    Parse dna_summary or rna_summary.
    Returns [] for negative/empty; otherwise list of {"name", "reads"}.
    """
    if not s:
        return []
    s = _clean_text(s)
    for neg in ('阴性', '未检出', '阴  性', '无疑似', '未发现', '未见'):
        if s.startswith(neg) or s == neg:
            return []
    if re.search(r'(?:细\s*菌|真\s*菌|病\s*毒|寄生虫)\s*[：:]', s):
        raw = _parse_structured(s)
    else:
        raw = _parse_inline(s)
    # 统一过滤噪音条目（定植菌提示、无关注释等）
    _NOISE = re.compile(r'定植菌|仅供参考|请结合临床考虑|疑似微生态')
    import re as _re
    return [p for p in raw
            if not _NOISE.search(p.get('name', ''))
            and not _re.search(r'^.*[^\d]\s*条\s*$', p.get('name', ''))]


# ─────────────────────────────────────────────
# 数据加载
# ─────────────────────────────────────────────

def load_reports(path: Path) -> dict:
    """Returns {(patient_id, report_year): [report_dict, ...]}"""
    data = defaultdict(list)
    with open(path, encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            pid = row['patient_id'].strip()
            yr  = row['report_year'].strip()
            if not pid or not yr:
                continue
            data[(pid, yr)].append({
                'report_date':        row.get('report_date', '').strip(),
                'department':         row.get('department', '').strip(),
                'clinical_suspicion': row.get('clinical_suspicion', '').strip(),
                'dna_pathogens':      parse_summary(row.get('dna_summary', '')),
                'rna_pathogens':      parse_summary(row.get('rna_summary', '')),
            })
    return dict(data)


def load_results(path: Path) -> dict:
    """
    Returns {(patient_id, report_year): {sample_id: {qc, pathogens}}}
    Only whitelisted input fields; no CRR/BSD.
    """
    data = defaultdict(lambda: defaultdict(lambda: {'qc': {}, 'pathogens': []}))
    with open(path, encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            pid  = row.get('patient_id', '').strip()
            yr   = row.get('report_year', '').strip()
            samp = row.get('Sample', '').strip()
            if not pid or not yr or not samp:
                continue
            key = (pid, yr)
            if not data[key][samp]['qc']:
                data[key][samp]['qc'] = {
                    f: row.get(f, '').strip() for f in SAMPLE_QC_FIELDS
                }
            data[key][samp]['pathogens'].append(
                {f: row.get(f, '').strip() for f in RESULT_INPUT_FIELDS}
            )
    return {k: dict(v) for k, v in data.items()}


# ─────────────────────────────────────────────
# 格式化 SFT messages
# ─────────────────────────────────────────────

def _format_pathogen_row(p: dict) -> str:
    name    = p.get('Species Chinese Name') or p.get('Species Latin Name', '')
    genus   = p.get('Genus Chinese Name') or p.get('Genus Latin Name', '')
    kingdom = p.get('Kingdom', '')
    gram    = p.get('Gram', '')
    s_reads = p.get('Species reads', '0')
    s_norm  = p.get('Species normalization reads', '')
    s_abun  = p.get('Species Relative Abundance', '')
    g_reads = p.get('Genus reads', '0')
    g_abun  = p.get('Genus Relative Abundance', '')
    g_rank  = p.get('Ranking of Genus', '')
    cov     = p.get('Coverage(ratio)', '')
    depth   = p.get('Depth', '')
    ident   = p.get('Identity', '')

    cols = [f"[{kingdom}/{gram}]"]
    if genus and genus != name:
        cols.append(f"属:{genus}(属reads={g_reads},丰度={g_abun}%,排名={g_rank})")
    cols.append(f"种:{name}")
    cols.append(f"种reads={s_reads}")
    if s_norm:  cols.append(f"标准化={s_norm}")
    if s_abun:  cols.append(f"丰度={s_abun}%")
    if cov:     cols.append(f"覆盖度={cov}")
    if depth:   cols.append(f"深度={depth}")
    if ident:   cols.append(f"一致性={ident}%")
    return "  " + " | ".join(cols)


def build_user_message(report: dict, samples: dict, max_species: int = 20) -> str:
    lines = [
        f"【临床主诉】{report['clinical_suspicion'] or '未提供'}",
        "",
    ]
    for samp_id, samp_data in sorted(samples.items()):
        qc   = samp_data['qc']
        pats = samp_data['pathogens']
        lines.append(f"【样本】{qc.get('Sample Type','未知')}（{samp_id}）")
        lines.append(
            f"  QC: 原始reads={qc.get('Raw Reads','')}, "
            f"去宿主率={qc.get('No Host Rate','')}%, "
            f"微生物clean比={qc.get('Micro Clean Ratio','')}%, "
            f"质控={qc.get('Form QC','')}"
        )
        lines.append(f"  检出物种（共{len(pats)}个，按种reads降序）：")

        def reads_key(p):
            try: return -int(float(p.get('Species reads', 0) or 0))
            except: return 0

        for p in sorted(pats, key=reads_key)[:max_species]:
            lines.append(_format_pathogen_row(p))
        if len(pats) > max_species:
            lines.append(f"  ...（另有{len(pats)-max_species}个低reads物种略去）")
        lines.append("")

    lines.append("请根据以上信息，判断本次mNGS检测中最可能的责任病原体，并说明判断依据。")
    return "\n".join(lines)


def build_assistant_message(dna_pathogens: list, rna_pathogens: list) -> str:
    def fmt(pl, label):
        if not pl:
            return f"{label}：未检出责任病原"
        items = [
            f"{p['name']}（{p['reads']}条）" if p.get('reads') is not None else p['name']
            for p in pl
        ]
        return f"{label}：{'、'.join(items)}"

    parts = [fmt(dna_pathogens, "DNA责任病原")]
    if rna_pathogens:
        parts.append(fmt(rna_pathogens, "RNA责任病原"))
    return "\n".join(parts)


# ─────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Build GMU SFT dataset")
    parser.add_argument('--test-ratio', type=float, default=0.2)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--max-species', type=int, default=20,
                        help='Max species rows per sample type, sorted by reads desc (default: 20)')
    args = parser.parse_args()

    print("Loading mngs_report.csv ...")
    reports = load_reports(REPORT_CSV)
    print(f"  {len(reports)} (patient_id, report_year) keys")

    print("Loading mngs_result.csv ...")
    results = load_results(RESULT_CSV)
    print(f"  {len(results)} (patient_id, report_year) keys")

    common_keys = sorted(set(reports) & set(results))
    print(f"  Intersection: {len(common_keys)} keys")

    # Patient-level split（防止同一患者跨train/test）
    patients = sorted({k[0] for k in common_keys})
    rng = random.Random(args.seed)
    rng.shuffle(patients)
    n_test = max(1, int(len(patients) * args.test_ratio))
    test_patients  = set(patients[:n_test])
    train_patients = set(patients[n_test:])

    train_keys = [k for k in common_keys if k[0] in train_patients]
    test_keys  = [k for k in common_keys if k[0] in test_patients]
    print(f"  Train: {len(train_keys)} samples / {len(train_patients)} patients")
    print(f"  Test:  {len(test_keys)} samples / {len(test_patients)} patients")

    stats = {
        "total_keys":      len(common_keys),
        "train_keys":      len(train_keys),
        "train_patients":  len(train_patients),
        "test_keys":       len(test_keys),
        "test_patients":   len(test_patients),
        "max_species":     args.max_species,
        "label_stats": {
            "dna_positive": 0, "dna_negative": 0,
            "rna_positive": 0, "rna_negative": 0,
        },
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def write_split(keys, out_path):
        with gzip.open(out_path, 'wt', encoding='utf-8') as f:
            for pid, yr in keys:
                reps  = reports[(pid, yr)]
                samps = results[(pid, yr)]

                # 多份报告取信息量最大的（责任病原最多 + 日期最新）
                best = max(
                    reps,
                    key=lambda r: (
                        len(r['dna_pathogens']) + len(r['rna_pathogens']),
                        r['report_date'],
                    )
                )
                dna_p = best['dna_pathogens']
                rna_p = best['rna_pathogens']

                if dna_p: stats["label_stats"]["dna_positive"] += 1
                else:      stats["label_stats"]["dna_negative"] += 1
                if rna_p: stats["label_stats"]["rna_positive"] += 1
                else:      stats["label_stats"]["rna_negative"] += 1

                record = {
                    "messages": [
                        {"role": "system",    "content": SYSTEM_PROMPT},
                        {"role": "user",      "content": build_user_message(best, samps, max_species=args.max_species)},
                        {"role": "assistant", "content": build_assistant_message(dna_p, rna_p)},
                    ],
                    "patient_id":    pid,
                    "report_year":   yr,
                    "report_date":   best['report_date'],
                    "department":    best['department'],
                    "is_negative":   (len(dna_p) == 0 and len(rna_p) == 0),
                    "dna_pathogens": dna_p,
                    "rna_pathogens": rna_p,
                    "n_reports":     len(reps),
                    "n_samples":     len(samps),
                }
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(f"  -> {out_path}")

    print("\nWriting train split ...")
    write_split(train_keys, OUT_TRAIN)
    print("Writing test split ...")
    write_split(test_keys, OUT_TEST)

    with open(OUT_STATS, 'w') as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print("\nDone. Stats:")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
