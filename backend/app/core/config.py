"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "AEGIS"
    app_version: str = "1.0.0"
    app_env: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    # Execution mode: "demo" uses deterministic fixtures for LLM responses while
    # keeping real DB, tools, math, workflows, approvals, and audit logs.
    aegis_mode: Literal["demo", "local"] = "demo"

    # Open-weight LLM configuration
    llm_provider: Literal["ollama", "transformers", "compatible_local", "demo"] = "ollama"
    llm_model: str = "qwen2.5:7b-instruct"
    ollama_base_url: str = "http://localhost:11434"
    llm_request_timeout_seconds: float = 120.0
    llm_temperature: float = 0.1
    llm_max_tokens: int = 2048

    # Optional local Transformers provider
    hf_model_id: str = "Qwen/Qwen2.5-7B-Instruct"
    hf_device: str = "auto"
    hf_load_in_4bit: bool = False

    # Optional OpenAI-compatible local inference server (vLLM / llama.cpp / LM Studio)
    compatible_local_base_url: str = "http://localhost:8080/v1"
    compatible_local_api_key: str = "local-no-key-required"

    # Local embeddings
    embedding_provider: Literal["sentence_transformers", "tfidf_fallback"] = "sentence_transformers"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = 384

    # Database
    database_url: str = "postgresql+psycopg://aegis:aegis_dev_password@localhost:5432/aegis"

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_enabled: bool = True

    # Security
    jwt_secret_key: str = Field(
        default="dev-only-change-this-secret-before-production-32chars-min"
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 720
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    rate_limit_per_minute: int = 120

    # Workflow execution limits
    workflow_max_retries: int = 2
    workflow_max_iterations: int = 24
    workflow_max_duration_seconds: int = 300
    workflow_max_model_calls: int = 40

    # Uploads
    upload_dir: str = "./uploads"
    max_upload_size_mb: int = 20

    # Seed
    seed_demo_data: bool = True
    seed_admin_email: str = "admin@aegis.local"
    seed_manager_email: str = "manager@aegis.local"
    seed_analyst_email: str = "analyst@aegis.local"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_llm_provider(self) -> str:
        if self.aegis_mode == "demo":
            return "demo"
        return self.llm_provider

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def upload_path(self) -> Path:
        p = Path(self.upload_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
