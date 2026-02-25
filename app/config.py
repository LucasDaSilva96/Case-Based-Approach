from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_env: str
    api_host: str
    api_port: int
    api_bearer_token: str
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    db_connect_retries: int
    db_connect_retry_delay_seconds: float
    default_lock_timeout_seconds: int


def load_settings() -> Settings:
    return Settings(
        app_name=os.getenv("APP_NAME", "Open Case Queue API"),
        app_env=os.getenv("APP_ENV", "dev"),
        api_host=os.getenv("API_HOST", "0.0.0.0"),
        api_port=int(os.getenv("API_PORT", "8000")),
        api_bearer_token=os.getenv("API_BEARER_TOKEN", ""),
        db_host=os.getenv("DB_HOST", "localhost"),
        db_port=int(os.getenv("DB_PORT", "3306")),
        db_name=os.getenv("DB_NAME", "case_queue"),
        db_user=os.getenv("DB_USER", "case_user"),
        db_password=os.getenv("DB_PASSWORD", "case_pass"),
        db_connect_retries=int(os.getenv("DB_CONNECT_RETRIES", "20")),
        db_connect_retry_delay_seconds=float(os.getenv("DB_CONNECT_RETRY_DELAY_SECONDS", "2")),
        default_lock_timeout_seconds=int(os.getenv("DEFAULT_LOCK_TIMEOUT_SECONDS", "300")),
    )


settings = load_settings()
