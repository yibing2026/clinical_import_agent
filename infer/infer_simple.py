#!/usr/bin/env python3
"""
简化版推理脚本 - 使用模拟数据进行测试
适用于快速验证环境是否配置正确
"""
import json
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM

# ============ 配置 ============
MODEL_DIR = "./model/Qwen3-8B"  # 模型路径，如果不存在会尝试从 HuggingFace 下载
MAX_NEW_TOKENS = 512
USE_CPU = False  # 设为 True 强制使用 CPU (慢很多)

# 模拟输入数据
SAMPLE_DATA = {
    "messages": [
        {
            "role": "system",
            "content": "请你扮演一个感染病分析师，结合患者的临床表型，通过分析患者体液内病原的基因组下一代测序（Next-Generation Sequencing, NGS）数据，找到可能导致患者临床表型的病原。"
        },
        {
            "role": "user",
            "content": "病原基本信息：{\n  \"类型\": \"细菌\",\n  \"种-拉丁名\": \"Staphylococcus aureus\",\n  \"种-中文名\": \"金黄色葡萄球菌\",\n  \"属-拉丁名\": \"Staphylococcus\",\n  \"属-中文名\": \"葡萄球菌属\"\n}。\n检出信息：\n种-检出序列数：1500。覆盖率：0.85。革兰氏染色：阳性。\n请判断该病原是否有害，请回答：无害、背景或有害。"
        }
    ],
    "UUID": "TEST-001",
    "Latin": "Staphylococcus_aureus",
    "Chinese": "金黄色葡萄球菌"
}


def main():
    print("=" * 60)
    print("PMAID 感染病病原分析系统 - 简化测试脚本")
    print("=" * 60)
    
    # 检查 CUDA 可用性
    if torch.cuda.is_available() and not USE_CPU:
        device = "cuda"
        print(f"✅ 使用 GPU: {torch.cuda.get_device_name(0)}")
        print(f"   GPU 内存: {torch.cuda.get_device_properties(0).total_memory / 1e9:.2f} GB")
    else:
        device = "cpu"
        if USE_CPU:
            print("⚠️  强制使用 CPU")
        else:
            print("⚠️  CUDA 不可用，使用 CPU (推理会很慢)")
    
    print(f"\n📦 加载模型: {MODEL_DIR}")
    print("   (如果本地没有模型，会从 HuggingFace 下载，约 15GB)")
    print("   首次下载可能需要较长时间...")
    
    try:
        # 加载 Tokenizer
        tokenizer = AutoTokenizer.from_pretrained(
            MODEL_DIR,
            trust_remote_code=True
        )
        
        # 加载模型
        if device == "cuda":
            model = AutoModelForCausalLM.from_pretrained(
                MODEL_DIR,
                trust_remote_code=True,
                torch_dtype=torch.bfloat16,
                device_map="auto",
            )
        else:
            model = AutoModelForCausalLM.from_pretrained(
                MODEL_DIR,
                trust_remote_code=True,
                torch_dtype=torch.float32,
                device_map="cpu",
            )
        model.eval()
        print("✅ 模型加载成功!")
        
    except Exception as e:
        print(f"❌ 模型加载失败: {e}")
        print("\n可能的解决方案:")
        print("1. 运行 python download_model.py 下载模型")
        print("2. 检查 MODEL_DIR 路径是否正确")
        print("3. 检查网络连接 (如需从 HuggingFace 下载)")
        return
    
    # 准备输入
    messages = SAMPLE_DATA["messages"]
    
    print("\n" + "=" * 60)
    print("📝 输入数据:")
    print("=" * 60)
    for msg in messages:
        print(f"\n【{msg['role']}】:")
        print(msg['content'][:200] + "..." if len(msg['content']) > 200 else msg['content'])
    
    # 应用 chat template
    prompt = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True
    )
    
    inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
    
    # 处理 Qwen 的终止符
    eos_ids = [tokenizer.eos_token_id]
    im_end_id = tokenizer.convert_tokens_to_ids("<|im_end|>")
    if im_end_id is not None and im_end_id != tokenizer.unk_token_id:
        eos_ids.append(im_end_id)
    
    print("\n" + "=" * 60)
    print("🤖 模型推理中...")
    print("=" * 60)
    
    # 推理
    with torch.no_grad():
        out = model.generate(
            **inputs,
            max_new_tokens=MAX_NEW_TOKENS,
            do_sample=True,
            temperature=0.3,
            top_p=0.95,
            repetition_penalty=1.05,
            eos_token_id=eos_ids,
            pad_token_id=tokenizer.eos_token_id,
        )
    
    # 解码输出
    full_output = tokenizer.decode(
        out[0][inputs["input_ids"].shape[-1]:],
        skip_special_tokens=True
    )
    
    print("\n📊 推理结果:")
    print("-" * 60)
    print(full_output)
    print("-" * 60)
    
    # 简单分析
    result_lower = full_output.lower()
    if "有害" in full_output or "pathogenic" in result_lower:
        print("\n⚠️  判断结果: 有害病原")
    elif "背景" in full_output or "background" in result_lower:
        print("\n📝 判断结果: 背景病原 (污染)")
    elif "无害" in full_output or "harmless" in result_lower:
        print("\n✅ 判断结果: 无害")
    else:
        print("\n❓ 判断结果: 不确定")
    
    print("\n" + "=" * 60)
    print("✅ 测试完成!")
    print("=" * 60)


if __name__ == "__main__":
    main()
