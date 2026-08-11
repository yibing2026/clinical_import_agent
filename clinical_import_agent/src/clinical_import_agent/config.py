"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from functools import lru_cache
from urllib.parse import urlparse

from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application-wide settings, loaded from env / .env file."""

    # ── Database ──────────────────────────────────────────────
    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/clinical_import",
        alias="DATABASE_URL",
    )

    # ── LLM ───────────────────────────────────────────────────
    llm_provider: str = Field(default="anthropic", alias="LLM_PROVIDER")

    # Anthropic
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    anthropic_model: str = Field(
        default="claude-sonnet-5-20251001", alias="ANTHROPIC_MODEL"
    )

    # OpenAI
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o", alias="OPENAI_MODEL")
    openai_base_url: str = Field(
        default="https://api.openai.com/v1", alias="OPENAI_BASE_URL"
    )

    # DeepSeek (OpenAI-compatible API)
    deepseek_api_key: str = Field(default="", alias="DEEPSEEK_API_KEY")
    deepseek_model: str = Field(default="deepseek-chat", alias="DEEPSEEK_MODEL")
    deepseek_base_url: str = Field(
        default="https://api.deepseek.com", alias="DEEPSEEK_BASE_URL"
    )

    # Qwen / 通义千问 (阿里云百炼 Token Plan, OpenAI-compatible API)
    qwen_api_key: str = Field(default="", alias="QWEN_API_KEY")
    qwen_model: str = Field(default="qwen-plus", alias="QWEN_MODEL")
    qwen_base_url: str = Field(
        default="https://dashscope.aliyuncs.com/compatible-mode/v1",
        alias="QWEN_BASE_URL",
    )

    # Local/Custom LLM (OpenAI-compatible API)
    local_llm_base_url: str = Field(
        default="http://localhost:8080/v1", alias="LOCAL_LLM_BASE_URL"
    )
    local_llm_model: str = Field(default="", alias="LOCAL_LLM_MODEL")
    local_llm_api_key: str = Field(default="", alias="LOCAL_LLM_API_KEY")

    # ── Application ───────────────────────────────────────────
    app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")
    upload_dir: Path = Field(default=Path("./uploads"), alias="UPLOAD_DIR")
    program_cache_dir: Path = Field(
        default=Path("./program_cache"), alias="PROGRAM_CACHE_DIR"
    )
    max_upload_size_mb: int = Field(default=500, alias="MAX_UPLOAD_SIZE_MB")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # ── Privacy ───────────────────────────────────────────────
    pseudonym_salt: str = Field(
        default_factory=lambda: secrets.token_urlsafe(32), alias="PSEUDONYM_SALT"
    )

    # Comma-separated browser origins. Same-origin requests do not need CORS.
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    # ── Retry ─────────────────────────────────────────────────
    max_llm_retries: int = Field(default=3, alias="MAX_LLM_RETRIES")
    llm_timeout_seconds: float = Field(default=60.0, alias="LLM_TIMEOUT_SECONDS")
    llm_retry_base_delay_seconds: float = Field(
        default=1.0, alias="LLM_RETRY_BASE_DELAY_SECONDS"
    )

    # ── Redis ─────────────────────────────────────────────────
    redis_url: str = Field(
        default="redis://localhost:6379/0", alias="REDIS_URL"
    )

    # ── ChromaDB (RAG) ────────────────────────────────────────
    chroma_persist_dir: Path = Field(
        default=Path("./chroma_db"), alias="CHROMA_PERSIST_DIR"
    )
    chroma_collection_name: str = Field(
        default="mapping_plans", alias="CHROMA_COLLECTION_NAME"
    )

    # ── Context Management ────────────────────────────────────
    max_context_tokens: int = Field(
        default=8000, alias="MAX_CONTEXT_TOKENS"
    )
    summarization_trigger_tokens: int = Field(
        default=6000, alias="SUMMARIZATION_TRIGGER_TOKENS"
    )
    context_window_messages: int = Field(
        default=20, alias="CONTEXT_WINDOW_MESSAGES"
    )

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    def ensure_dirs(self) -> None:
        """Create required directories if they don't exist."""
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.program_cache_dir.mkdir(parents=True, exist_ok=True)

    def validate_llm_configuration(self) -> None:
        """Fail early for an active remote LLM with incomplete configuration."""
        provider = self.llm_provider.strip().lower()
        if provider in {"", "demo"}:
            return

        provider_config = {
            "anthropic": (self.anthropic_api_key, self.anthropic_model, None),
            "openai": (self.openai_api_key, self.openai_model, self.openai_base_url),
            "deepseek": (self.deepseek_api_key, self.deepseek_model, self.deepseek_base_url),
            "qwen": (self.qwen_api_key, self.qwen_model, self.qwen_base_url),
            "local": (self.local_llm_api_key, self.local_llm_model, self.local_llm_base_url),
        }
        if provider not in provider_config:
            raise ValueError(f"Unsupported LLM_PROVIDER: {self.llm_provider!r}")

        api_key, model, base_url = provider_config[provider]
        if provider != "local" and not api_key.strip():
            raise ValueError(f"{provider.upper()} API key is not configured")
        if not model.strip():
            raise ValueError(f"Model is not configured for LLM_PROVIDER={provider}")
        if base_url:
            parsed = urlparse(base_url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError(f"Invalid base URL for LLM_PROVIDER={provider}: {base_url!r}")
        if self.max_llm_retries < 0:
            raise ValueError("MAX_LLM_RETRIES cannot be negative")
        if self.llm_timeout_seconds <= 0:
            raise ValueError("LLM_TIMEOUT_SECONDS must be greater than zero")
        if self.llm_retry_base_delay_seconds < 0:
            raise ValueError("LLM_RETRY_BASE_DELAY_SECONDS cannot be negative")


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings singleton."""
    return Settings()
