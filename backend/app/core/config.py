"""Application settings loaded from environment variables via Pydantic Settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Kinly API"
    app_env: Literal["development", "testing", "staging", "production"] = "development"
    app_version: str = "1.0.0"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    log_json: bool = True
    default_language: Literal["ar", "en"] = "ar"
    allowed_origins: str = "http://localhost:3000,http://localhost:5173,http://localhost:8080"

    # Server
    backend_host: str = "0.0.0.0"  # noqa: S104
    backend_port: int = 8000
    workers: int = 2

    # PostgreSQL
    database_url: str = (
        "postgresql+asyncpg://kinly_user:kinly_dev_password_change_me@localhost:5432/kinly"
    )
    database_pool_size: int = 20
    database_max_overflow: int = 10
    database_echo: bool = False

    # Redis
    redis_url: str = "redis://:kinly_redis_dev_password_change_me@localhost:6379/0"
    rate_limit_enabled: bool = True
    rate_limit_default_per_minute: int = 120
    rate_limit_auth_per_minute: int = 15
    rate_limit_ai_per_minute: int = 30

    # Security & JWT
    jwt_secret_key: str = Field(
        default="CHANGE_ME_DEV_ONLY_KINLY_JWT_SECRET_KEY_AT_LEAST_32_BYTES",
        min_length=32,
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    encryption_key: str = ""

    # Private S3 / MinIO Verification Document Storage
    s3_endpoint_url: str = "http://localhost:9000"
    s3_public_endpoint_url: str = "http://localhost:9000"
    s3_region: str = "us-east-1"
    s3_access_key: str = "kinly_minio_admin"
    s3_secret_key: str = "kinly_minio_secret_change_me"  # noqa: S105
    s3_verification_bucket: str = "kinly-verification-docs"
    s3_presigned_url_expires_seconds: int = 300
    max_upload_size_bytes: int = 5 * 1024 * 1024  # 5 MB
    retention_delete_verification_docs_on_final_decision: bool = True

    # AI / ML Microservice Integration URLs (optional; built-in fallbacks active when empty)
    matching_service_url: str = ""
    matching_service_timeout_seconds: float = 8.0
    handoff_service_url: str = ""
    handoff_service_timeout_seconds: float = 20.0
    fee_service_url: str = ""
    fee_service_timeout_seconds: float = 8.0
    ml_internal_api_key: str = "kinly_internal_ml_dev_key"

    # External LLM Gateway (server-side only; never exposed to browser)
    llm_api_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 20.0
    llm_zero_data_retention: bool = True

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _clean_origins(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else "http://localhost:3000"

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
