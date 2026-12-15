"""Application settings, loaded from environment variables (see ../.env.example)."""

from __future__ import annotations

import os
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    # App
    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000"

    # LLM (via LiteLLM). LLM_MODEL=fake uses the deterministic offline model (dev/tests).
    llm_model: str = "gpt-4o-mini"
    router_model: str = ""  # cheap model for router/grader; falls back to llm_model
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536
    llm_max_output_tokens: int = 1200
    llm_timeout_s: float = 60.0

    # Database / cache
    database_url: str = "postgresql+psycopg://codeviva:codeviva@db:5432/codeviva"
    redis_url: str = "redis://redis:6379/0"

    # Auth
    auth_secret: str = ""
    github_app_id: str = ""
    github_app_private_key: str = ""
    github_token: str = ""  # optional PAT used only to raise public API rate limits

    # Limits
    daily_token_budget: int = 200_000
    max_repo_mb: int = 100
    max_files: int = 5_000
    max_file_bytes: int = 1_000_000
    max_extracted_mb: int = 500
    max_compression_ratio: int = 100
    index_timeout_s: int = 600
    chat_rate_per_hour: int = 30
    index_rate_per_day: int = 5
    global_kill_switch: bool = False

    # Demo
    demo_repo_url: str = "https://github.com/pallets/itsdangerous"
    demo_repo_ref: str = "2.2.0"

    # Run index jobs inside the API process instead of the arq worker (tests / single-process dev)
    index_inline: bool = False

    retrieval_top_k: int = Field(default=8, ge=1, le=20)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_router_model(self) -> str:
        return self.router_model or self.llm_model


def scrub_empty_provider_keys() -> None:
    """`.env.example` ships `OPENAI_API_KEY=` etc. LiteLLM treats a *set but empty* variable
    as a configured key, which would disable offline mode; drop empty ones instead."""
    for name in list(os.environ):
        if name.endswith(("_API_KEY", "_API_BASE", "_API_TOKEN")) and not os.environ[name].strip():
            del os.environ[name]


@lru_cache
def get_settings() -> Settings:
    scrub_empty_provider_keys()
    return Settings()
