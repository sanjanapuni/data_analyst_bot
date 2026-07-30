from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    telegram_bot_token: str = Field(alias="TELEGRAM_BOT_TOKEN")
    openai_api_key: str = Field(alias="OPENAI_API_KEY")
    public_base_url: str = Field(alias="PUBLIC_BASE_URL")

    openai_model: str = Field(default="gpt-5.5", alias="OPENAI_MODEL")
    openai_reasoning_effort: Literal["none", "low", "medium", "high", "xhigh"] = Field(
        default="medium", alias="OPENAI_REASONING_EFFORT"
    )
    openai_timeout_seconds: float = Field(default=210.0, alias="OPENAI_TIMEOUT_SECONDS")
    openai_max_output_tokens: int = Field(default=4000, alias="OPENAI_MAX_OUTPUT_TOKENS")

    reply_mode: Literal["auto", "wrapped", "answer_only"] = Field(
        default="auto", alias="REPLY_MODE"
    )
    history_limit: int = Field(default=12, alias="HISTORY_LIMIT")
    conversation_gap_minutes: int = Field(default=30, alias="CONVERSATION_GAP_MINUTES")
    skip_context_only_turns: bool = Field(default=True, alias="SKIP_CONTEXT_ONLY_TURNS")
    max_reply_chars: int = Field(default=4096, alias="MAX_REPLY_CHARS")

    data_dir: Path = Field(default=Path("data"), alias="DATA_DIR")
    database_filename: str = Field(default="bot.sqlite3", alias="DATABASE_FILENAME")

    enable_web_search: bool = Field(default=True, alias="ENABLE_WEB_SEARCH")
    enable_code_interpreter: bool = Field(default=True, alias="ENABLE_CODE_INTERPRETER")
    prefetch_dataset_urls: bool = Field(default=True, alias="PREFETCH_DATASET_URLS")
    max_download_bytes: int = Field(default=25_000_000, alias="MAX_DOWNLOAD_BYTES")
    max_prefetched_files: int = Field(default=3, alias="MAX_PREFETCHED_FILES")

    allowed_user_ids: str = Field(default="", alias="ALLOWED_USER_IDS")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    port: int = Field(default=8000, alias="PORT")

    @field_validator("public_base_url")
    @classmethod
    def normalize_public_base_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if not value.startswith(("https://", "http://")):
            raise ValueError("PUBLIC_BASE_URL must start with http:// or https://")
        return value

    @field_validator(
        "history_limit",
        "conversation_gap_minutes",
        "max_reply_chars",
        "max_download_bytes",
        "max_prefetched_files",
    )
    @classmethod
    def positive_integer(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("value must be positive")
        return value

    @property
    def database_path(self) -> Path:
        return self.data_dir / self.database_filename

    @property
    def allowed_user_id_set(self) -> set[int]:
        if not self.allowed_user_ids.strip():
            return set()
        return {
            int(item.strip())
            for item in self.allowed_user_ids.split(",")
            if item.strip()
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
