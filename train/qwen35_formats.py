from __future__ import annotations

import re
from typing import Any


LABEL_SET = ("有害", "背景", "无害")


def content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(item.get("text", "") for item in content if isinstance(item, dict) and item.get("type") == "text")
    return str(content)


def text_to_content(text: str) -> list[dict[str, str]]:
    return [{"type": "text", "text": text}]


def normalize_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = []
    for message in messages:
        normalized.append(
            {
                "role": message["role"],
                "content": text_to_content(content_to_text(message.get("content", ""))),
            }
        )
    return normalized


def extract_label(text: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    verdict_match = re.search(r"结论[:：]\s*(无害|背景|有害)", cleaned)
    if verdict_match:
        return verdict_match.group(1)
    for label in LABEL_SET:
        if label in cleaned:
            return label
    return cleaned


def build_label_only_prompt(messages: list[dict[str, Any]], constrain_output: bool = False) -> list[dict[str, Any]]:
    prompt_messages = normalize_messages(messages[:-1])
    if constrain_output and prompt_messages and prompt_messages[-1]["role"] == "user":
        last_text = content_to_text(prompt_messages[-1]["content"])
        prompt_messages[-1]["content"] = text_to_content(
            f"{last_text}\n\n/no_think\n\n请只输出最终判断，且只能输出以下三个词之一：无害、背景、有害。不要输出分析过程、思考过程或额外解释。"
        )
    return prompt_messages


def build_label_only_target(messages: list[dict[str, Any]]) -> str:
    return content_to_text(messages[-1]["content"]).strip()


def build_analysis_label_prompt(messages: list[dict[str, Any]], constrain_output: bool = False) -> list[dict[str, Any]]:
    normalized = normalize_messages(messages)
    system_messages = [message for message in normalized if message["role"] == "system"]
    user_texts = [content_to_text(message["content"]).strip() for message in normalized if message["role"] == "user"]
    merged_user = "\n\n".join(text for text in user_texts if text)
    if constrain_output:
        merged_user = (
            f"{merged_user}\n\n"
            "请先给出简短分析，再单独输出最终结论。格式必须是：\n"
            "分析：...\n"
            "结论：无害/背景/有害"
        )
    prompt_messages = list(system_messages)
    prompt_messages.append({"role": "user", "content": text_to_content(merged_user)})
    return prompt_messages


def build_analysis_label_target(messages: list[dict[str, Any]]) -> str:
    normalized = normalize_messages(messages)
    assistant_texts = [content_to_text(message["content"]).strip() for message in normalized if message["role"] == "assistant"]
    if not assistant_texts:
        return ""
    analysis_parts = [text for text in assistant_texts[:-1] if text]
    label = assistant_texts[-1]
    if analysis_parts:
        analysis_text = "\n".join(analysis_parts)
        return f"分析：{analysis_text}\n结论：{label}"
    return f"结论：{label}"


def build_prompt_and_target(
    messages: list[dict[str, Any]],
    supervision_mode: str,
    constrain_output: bool = False,
) -> tuple[list[dict[str, Any]], str]:
    if supervision_mode == "label_only":
        return build_label_only_prompt(messages, constrain_output=constrain_output), build_label_only_target(messages)
    if supervision_mode == "analysis_label":
        return build_analysis_label_prompt(messages, constrain_output=constrain_output), build_analysis_label_target(messages)
    raise ValueError(f"Unsupported supervision_mode: {supervision_mode}")
