"""Application configuration."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://wallet:wallet_pass@localhost:5432/digital_wallet"
    api_port: int = 8000
    llm_provider: str = "mock"
    openai_api_key: str = ""
    gemini_api_key: str = ""
    reconciliation_cron_hour: int = 2
    reconciliation_cron_minute: int = 0


settings = Settings()
