from functools import lru_cache
from typing import Literal

from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://arcp:arcp@localhost:5432/arcp"

    chat_provider: Literal["openai_compatible", "ollama", "gemini"] = "openai_compatible"
    chat_base_url: HttpUrl = "http://localhost:8001"
    chat_model: str = "gemma"
    chat_timeout_seconds: float = 60
    gemini_api_key: str | None = None
    gemini_api_method: Literal["generateContent", "streamGenerateContent"] = "streamGenerateContent"
    gemini_thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = "HIGH"
    gemini_enable_google_search: bool = True

    embedding_provider: Literal["openai_compatible", "ollama"] = "ollama"
    embedding_base_url: HttpUrl = "http://localhost:8002"
    embedding_model: str = "nomic-embed-text"
    embedding_timeout_seconds: float = 30

    similarity_threshold: float = Field(default=0.90, ge=0, le=1)
    cache_ttl_seconds: int = Field(default=86_400, ge=1)
    estimated_llm_cost_per_1k_tokens: float = Field(default=0.0, ge=0)
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
