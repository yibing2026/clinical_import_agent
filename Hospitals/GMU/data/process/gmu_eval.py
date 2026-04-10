"""
GMU mNGS SFT 数据集评估脚本 v2（结构化输出版）

使用方法：
  1. 数据集自检（无需跑模型）：
     python gmu_eval_v2.py --mode self_check

  2. 模型推理后评估（需要提供 predictions 文件）：
     python gmu_eval_v2.py --mode eval --pred predictions.jsonl

predictions.jsonl 格式：每行 {"prediction": "模型输出文本"}
行数须与 sft_test.jsonl 一致（按顺序对齐）

输出格式（结构化）：
  【责任病原】
  细菌：铜绿假单胞菌(851)、肺炎克雷伯菌(1466)
  真菌：耶氏肺孢子菌(2685)
  病毒：人类疱疹病毒5型(3393)
  寄生虫：无

  阴性：
  【责任病原】
  阴性
"""
import json, re, argparse
from pathlib import Path

OUT_DIR = Path('/data/PMAID/zhaoym/project/PMAID/Hospitals/GMU/data/process')


# ── 解析器 ────────────────────────────────────────────────────────────────────
def parse_output(text: str) -> set:
    """
    从结构化输出中提取病原名集合（忽略 reads 数）。
    匹配 物种名(reads) 或 物种名（reads） 格式。
    阴性样本返回空集合。
    """
    if not isinstance(text, str):
        return set()
    # 标准阴性格式
    if re.search(r'【责任病原】\s*\n\s*阴性', text):
        return set()
    # 提取所有 物种名(reads) 条目，忽略 "无" 行
    items = re.findall(r'([^\n：、(（\s][^(（\n]*?)\s*[（(](\d+)[)）]', text)
    result = set()
    for name, _ in items:
        name = name.strip()
        if name and name not in ('无', '阴性'):
            result.add(name)
    return result


def normalize_name(name: str) -> str:
    """名称标准化，用于模糊匹配"""
    name = re.sub(r'[（(][^)）]{1,6}[)）]', '', name)
    name = re.sub(r'[A-Za-z]型$', '', name)
    name = re.sub(r'\d+型$', '型', name)
    name = name.replace('人类疱疹病毒', '人疱疹病毒')
    name = name.replace('分枝杆菌复合群', '分枝杆菌')
    return name.strip()


def soft_match(name: str, candidate_set: set) -> bool:
    """模糊匹配：任意一方包含另一方即算匹配"""
    n = normalize_name(name)
    for c in candidate_set:
        c_norm = normalize_name(c)
        if n == c_norm or n in c_norm or c_norm in n:
            return True
    return False


def compute_f1(pred_set: set, ref_set: set) -> dict:
    """计算 species-level precision / recall / F1（支持模糊匹配）"""
    if not ref_set and not pred_set:
        return {'precision': 1.0, 'recall': 1.0, 'f1': 1.0, 'tp': 0, 'fp': 0, 'fn': 0}
    if not ref_set:
        return {'precision': 0.0, 'recall': 1.0, 'f1': 0.0,
                'tp': 0, 'fp': len(pred_set), 'fn': 0}
    if not pred_set:
        return {'precision': 1.0, 'recall': 0.0, 'f1': 0.0,
                'tp': 0, 'fp': 0, 'fn': len(ref_set)}

    tp = sum(1 for p in pred_set if soft_match(p, ref_set))
    fp = len(pred_set) - tp
    fn = sum(1 for r in ref_set if not soft_match(r, pred_set))
    p  = tp / len(pred_set)
    r  = tp / len(ref_set)
    f1 = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
    return {'precision': p, 'recall': r, 'f1': f1, 'tp': tp, 'fp': fp, 'fn': fn}


# ── 模式1：数据集自检 ─────────────────────────────────────────────────────────
def self_check():
    print("=== 数据集自检（结构化输出格式）===\n")

    records = []
    for fname in ['sft_train.jsonl', 'sft_test.jsonl']:
        path = OUT_DIR / fname
        if not path.exists():
            print(f"  [跳过] {fname} 不存在")
            continue
        with open(path) as f:
            for line in f:
                records.append(json.loads(line))

    if not records:
        print("  没有找到任何数据文件。")
        return

    neg_label = neg_text = mismatch = 0
    path_counts = []

    for r in records:
        asst      = r['messages'][2]['content']
        meta      = r.get('_meta', {})
        is_neg_lb = meta.get('is_negative', False)

        pathogens  = parse_output(asst)
        is_neg_txt = (len(pathogens) == 0)

        if is_neg_lb:  neg_label += 1
        if is_neg_txt: neg_text  += 1
        if is_neg_lb != is_neg_txt:
            mismatch += 1

        if not is_neg_txt:
            path_counts.append(len(pathogens))

    print(f"总样本: {len(records)}")
    print(f"标签阴性: {neg_label}  文本解析阴性: {neg_text}")
    print(f"标签 vs 文本不一致: {mismatch} ({mismatch/len(records)*100:.1f}%)")
    print()

    if path_counts:
        path_counts.sort()
        n = len(path_counts)
        print(f"阳性样本检出病原数:")
        print(f"  中位={path_counts[n//2]}  "
              f"P90={path_counts[int(n*0.9)]}  "
              f"max={path_counts[-1]}")
    print()

    # 解析器示例
    print("=== 解析器示例 ===")
    examples = [
        "【责任病原】\n细菌：铜绿假单胞菌(851)、阴沟肠杆菌复合群(31)\n真菌：耶氏肺孢子菌(2685)\n病毒：人类疱疹病毒5型(3393)\n寄生虫：无",
        "【责任病原】\n阴性",
        "【责任病原】\n细菌：无\n真菌：无\n病毒：人类疱疹病毒4型(842)\n寄生虫：无",
    ]
    for e in examples:
        print(f"  输入: {e[:80].replace(chr(10), ' | ')}")
        print(f"  解析: {parse_output(e)}")
        print()


# ── 模式2：模型评估 ─────────────────────────────────────────────────────────
def eval_model(pred_path: str):
    print(f"=== 模型评估: {pred_path} ===\n")

    refs = []
    with open(OUT_DIR / 'sft_test.jsonl') as f:
        for line in f:
            d = json.loads(line)
            refs.append(d['messages'][2]['content'])

    preds = []
    with open(pred_path) as f:
        for line in f:
            d = json.loads(line)
            preds.append(d.get('prediction', d.get('output', '')))

    if len(refs) != len(preds):
        raise ValueError(f"数量不匹配: refs={len(refs)}, preds={len(preds)}")

    pos_p = pos_r = pos_f = []
    pos_p, pos_r, pos_f = [], [], []
    neg_correct = neg_total = 0
    format_ok = format_bad = 0

    for ref_text, pred_text in zip(refs, preds):
        ref_set  = parse_output(ref_text)
        pred_set = parse_output(pred_text)

        # 检查输出格式是否合规
        if '【责任病原】' in pred_text:
            format_ok += 1
        else:
            format_bad += 1

        if not ref_set:
            neg_total += 1
            if not pred_set:
                neg_correct += 1
        else:
            m = compute_f1(pred_set, ref_set)
            pos_p.append(m['precision'])
            pos_r.append(m['recall'])
            pos_f.append(m['f1'])

    n_pos = len(pos_f)
    if n_pos > 0:
        print(f"正样本 ({n_pos} 条):")
        print(f"  Precision  均值={sum(pos_p)/n_pos:.3f}  "
              f"中位={sorted(pos_p)[n_pos//2]:.3f}")
        print(f"  Recall     均值={sum(pos_r)/n_pos:.3f}  "
              f"中位={sorted(pos_r)[n_pos//2]:.3f}")
        print(f"  F1         均值={sum(pos_f)/n_pos:.3f}  "
              f"中位={sorted(pos_f)[n_pos//2]:.3f}")
    print()
    if neg_total > 0:
        print(f"负样本阴性准确率: {neg_correct}/{neg_total} = "
              f"{neg_correct/neg_total*100:.1f}%")
    print()
    total = format_ok + format_bad
    print(f"格式合规率: {format_ok}/{total} = {format_ok/total*100:.1f}%  "
          f"(含【责任病原】标记)")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['self_check', 'eval'], default='self_check')
    parser.add_argument('--pred', type=str, default=None, help='预测结果文件路径')
    args = parser.parse_args()

    if args.mode == 'self_check':
        self_check()
    elif args.mode == 'eval':
        assert args.pred, '--pred 必须指定'
        eval_model(args.pred)
