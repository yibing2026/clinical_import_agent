import json
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM

MODEL_DIR = "./model/Qwen3-8B"
INPUT_JSONL = "./renjiTest5.jsonl"
MAX_NEW_TOKENS = 512

def load_one(path):
    with open(path, "r", encoding="utf-8") as f:
        line = f.readline()
    return json.loads(line)

def main():
    sample = load_one(INPUT_JSONL)

    messages = sample["messages"]

    tokenizer = AutoTokenizer.from_pretrained(
        MODEL_DIR, trust_remote_code=True
    )
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_DIR,
        trust_remote_code=True,
        torch_dtype=torch.bfloat16,
        device_map="auto",
    )
    model.eval()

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

    full_output = tokenizer.decode(
        out[0][inputs["input_ids"].shape[-1]:],
        skip_special_tokens=True
    )

    print("\n========== 推理结果 ==========\n")
    print(full_output)
    print("\n======================================\n")

if __name__ == "__main__":
    main()

