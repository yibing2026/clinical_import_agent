"""Token counting and context window management.

Uses tiktoken when available; falls back to character-based estimation (~4 chars/token).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

try:
    import tiktoken

    _TIKTOKEN_AVAILABLE = True
except ImportError:
    _TIKTOKEN_AVAILABLE = False


@lru_cache(maxsize=4)
def _get_encoding(model: str = "gpt-4o"):
    """Return the tiktoken encoding for a model, if available."""
    if not _TIKTOKEN_AVAILABLE:
        return None
    try:
        return tiktoken.encoding_for_model(model)
    except KeyError:
        return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str, model: str = "gpt-4o") -> int:
    """Count tokens in a plain string. Falls back to char-based estimation."""
    enc = _get_encoding(model)
    if enc is not None:
        return len(enc.encode(text))
    # Fallback: ~4 characters per token (rough approximation)
    return max(1, len(text) // 4)


def count_message_tokens(messages: list[dict[str, Any]], model: str = "gpt-4o") -> int:
    """Approximate token count for a list of message dicts.

    Per OpenAI token counting guidelines, each message has ~4 tokens
    of overhead (role + formatting).
    Falls back to char-based estimation if tiktoken unavailable.
    """
    enc = _get_encoding(model)
    total = 0
    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, str):
            if enc is not None:
                total += len(enc.encode(content))
            else:
                total += max(1, len(content) // 4)
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and "text" in block:
                    text = block["text"]
                    if enc is not None:
                        total += len(enc.encode(text))
                    else:
                        total += max(1, len(text) // 4)
        total += 4  # message overhead
    return total + 2  # reply priming


def token_budget_remaining(
    messages: list[dict[str, Any]],
    max_tokens: int = 8000,
    model: str = "gpt-4o",
) -> int:
    """How many tokens remain in the budget."""
    used = count_message_tokens(messages, model)
    return max(0, max_tokens - used)
