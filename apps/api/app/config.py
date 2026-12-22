from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./dev.db"
    data_dir: Path = REPO_ROOT / "data"
    web_base_url: str = "http://localhost:3000"
    trusted_proxy_hops: int = 0

    admin_api_key: str = ""
    supabase_url: str = ""
    supabase_jwt_secret: str = ""

    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = ""
    llm_timeout_seconds: float = 4.0
    llm_input_usd_per_million: float = 0.0
    llm_output_usd_per_million: float = 0.0
    llm_experiment_percent: int = 50

    ncbi_api_key: str = ""
    ncbi_contact_email: str = ""

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_api_base: str = ""

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    email_from: str = "hello@example.com"
    business_postal_address: str = ""

    sentry_dsn: str = ""
    product_verification_max_age_days: int = 90
    anonymous_retention_days: int = 365
    rate_limit_per_minute: int = 30

    @property
    def demo_catalog_allowed(self) -> bool:
        return self.environment != "production"

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key and self.llm_model)

    @model_validator(mode="after")
    def production_requirements(self):
        if self.environment != "production":
            return self
        problems = []
        if self.database_url.startswith("sqlite"):
            problems.append("DATABASE_URL must point to PostgreSQL")
        if len(self.admin_api_key) < 32:
            problems.append("ADMIN_API_KEY must be at least 32 characters")
        if self.stripe_secret_key and not self.stripe_webhook_secret:
            problems.append("STRIPE_WEBHOOK_SECRET is required with STRIPE_SECRET_KEY")
        if self.smtp_host and not self.business_postal_address:
            problems.append("BUSINESS_POSTAL_ADDRESS is required to send email")
        if self.trusted_proxy_hops < 1:
            problems.append(
                "TRUSTED_PROXY_HOPS must be at least 1, or all visitors share one limit"
            )
        if not self.web_base_url.startswith("https://"):
            problems.append("WEB_BASE_URL must use https")
        if problems:
            raise ValueError("; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
