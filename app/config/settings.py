from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).parent.parent.parent / ".env",
        case_sensitive=False,
    )

    app_name: str = "HR Resume Processor"
    env: str = "dev"

    # Neo4j
    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str

    # Multi-tenant
    default_tenant_id: str = "hr_org_1"

    # Concurrency
    max_concurrent_resumes: int = 5

    # ---- Legacy session settings (kept for backward compatibility) ----
    session_ttl_minutes: int = 10080
    session_cookie_name: str = "neurohire_session"
    # ---- Concurrency controls ----
    llm_per_key_concurrency: int = 2          # per API key parallel calls
    per_tenant_resume_concurrency: int = 3    # per tenant parallel resumes
    # Bootstrap admin (optional)
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None
    bootstrap_admin_tenant_id: str | None = None

    # ---- LLM ----
    deepseek_api_key: str | None = None
    deepseek_api_key_2: str | None = None
    deepseek_api_key_3: str | None = None
    deepseek_model_name: str = "deepseek-chat"

    # ---- JWT (NEW) ----
    jwt_secret: str  # MUST be set in .env
    jwt_algorithm: str = "HS256"
    jwt_access_token_minutes: int = 60 * 24  # 24 hours

    # ---- Redis Sessions ----
    redis_url: str = "redis://localhost:6379/0"
    redis_session_ttl_seconds: int = 86400  # 24 hours
    redis_session_prefix: str = "hr_sessions:"

    def deepseek_api_keys(self) -> list[str]:
        keys = [self.deepseek_api_key, self.deepseek_api_key_2, self.deepseek_api_key_3]
        return [k for k in keys if k]

@lru_cache
def get_settings() -> Settings:
    return Settings()
