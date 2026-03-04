#!/usr/bin/env python3
"""
演示版推理脚本 - 使用 sample_input.jsonl 进行测试
"""
import json
import time
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM

MODEL_DIR = "./model/Qwen3-8B"  # 本地模型路径
INPUT_JSONL = "./sample_input.jsonl"  # 使用示例数据
MAX_NEW_TOKENS = 512


def load_one(path):
    with open(path, "r", encoding="utf-8") as f:
        line = f.readline()
    return json.loads(line)


def format_time(seconds):
    """格式化时间显示"""
    if seconds < 1:
        return f"{seconds*1000:.2f} ms"
    elif seconds < 60:
        return f"{seconds:.2f} s"
    else:
        minutes = int(seconds // 60)
        secs = seconds % 60
        return f"{minutes}m {secs:.2f}s"


def main():
    # 总计时器
    total_start_time = time.time()
    
    print("=" * 60)
    print("PMAID 推理演示")
    print("=" * 60)
    
    # 加载示例数据
    print(f"\n📂 加载数据: {INPUT_JSONL}")
    try:
        sample = load_one(INPUT_JSONL)
        print(f"✅ 数据加载成功")
        print(f"   样本ID: {sample['UUID']}")
        print(f"   病原: {sample['Chinese']} ({sample['Latin']})")
    except Exception as e:
        print(f"❌ 加载数据失败: {e}")
        return
    
    messages = sample["messages"]
    
    # 显示对话内容
    print("\n" + "-" * 60)
    print("💬 对话内容:")
    print("-" * 60)
    for i, msg in enumerate(messages):
        print(f"\n[{i+1}] {msg['role']}:")
        content = msg['content']
        if len(content) > 300:
            print(f"    {content[:300]}...")
        else:
            print(f"    {content}")
    
    # 加载模型
    print("\n" + "-" * 60)
    print("🤖 加载模型...")
    print("-" * 60)
    print(f"模型路径: {MODEL_DIR}")
    print("(如果本地没有模型，会自动从 HuggingFace 下载)")
    
    load_start_time = time.time()
    
    try:
        tokenizer = AutoTokenizer.from_pretrained(
            MODEL_DIR, trust_remote_code=True
        )
        print("🚀 使用 CUDA GPU 加速")
        model = AutoModelForCausalLM.from_pretrained(
            MODEL_DIR,
            trust_remote_code=True,
            torch_dtype=torch.bfloat16,
            device_map="auto",
        )
        model.eval()
        
        load_end_time = time.time()
        load_duration = load_end_time - load_start_time
        print(f"✅ 模型加载成功! (耗时: {format_time(load_duration)})")
    except Exception as e:
        print(f"❌ 模型加载失败: {e}")
        print("\n请确保:")
        print("1. 模型文件存在于 MODEL_DIR 指定的路径")
        print("2. 或网络连接正常以从 HuggingFace 下载")
        return
    
    # 准备输入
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
    
    print(f"\n输入 token 数: {inputs['input_ids'].shape[-1]}")
    print("🔄 开始推理...")
    
    # 推理计时
    infer_start_time = time.time()
    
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
    
    infer_end_time = time.time()
    infer_duration = infer_end_time - infer_start_time
    
    full_output = tokenizer.decode(
        out[0][inputs["input_ids"].shape[-1]:],
        skip_special_tokens=True
    )
    
    # 计算性能指标
    input_token_count = inputs["input_ids"].shape[-1]
    output_token_count = out[0].shape[-1] - input_token_count
    tokens_per_second = output_token_count / infer_duration if infer_duration > 0 else 0
    
    print("\n" + "=" * 60)
    print("📊 推理结果")
    print("=" * 60)
    print(full_output)
    print("=" * 60)
    
    # 性能指标输出
    print("\n" + "-" * 60)
    print("📈 性能指标")
    print("-" * 60)
    print(f"   ⏱️  模型加载耗时: {format_time(load_duration)}")
    print(f"   ⏱️  推理耗时:     {format_time(infer_duration)}")
    print(f"   🔢 输入 tokens:  {input_token_count}")
    print(f"   🔢 输出 tokens:  {output_token_count}")
    print(f"   ⚡ 生成速度:     {tokens_per_second:.2f} tokens/s")
    
    # 结果分析
    output_lower = full_output.lower()
    if "有害" in full_output:
        result = "⚠️ 有害病原"
    elif "背景" in full_output:
        result = "📝 背景病原"
    elif "无害" in full_output:
        result = "✅ 无害"
    else:
        result = "❓ 不确定"
    
    # 总耗时
    total_end_time = time.time()
    total_duration = total_end_time - total_start_time
    
    print(f"\n判断结果: {result}")
    print("\n" + "-" * 60)
    print(f"⏱️  总耗时: {format_time(total_duration)}")
    print("-" * 60)
    print("\n✅ 推理完成!")


if __name__ == "__main__":
    main()
