from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV) if ROOT_ENV.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "PlaceWise"
    ENVIRONMENT: str = "development"
    DEMO_MODE: bool = True

    DATABASE_URL: str = "postgresql+psycopg://placewise:placewise@localhost:5433/placewise"
    DIRECT_URL: str = ""

    JWT_SECRET: str = "dev-insecure-change-me-placewise-secret"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 720
    CSRF_SECRET: str = "dev-insecure-csrf-change-me"
    COOKIE_SECURE: bool = False
    LOGIN_RATE_LIMIT_ATTEMPTS: int = 5
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 60

    # Student self-signup is blocked when empty
    ALLOWED_STUDENT_EMAIL_DOMAINS: str = "placewise.edu,student.placewise.edu"

    LLM_PROVIDER: str = "none"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"

    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def allowed_student_domains(self) -> list[str]:
        return [
            d.strip().lower()
            for d in self.ALLOWED_STUDENT_EMAIL_DOMAINS.split(",")
            if d.strip()
        ]

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def effective_direct_url(self) -> str:
        return self.DIRECT_URL.strip() or self.DATABASE_URL


@lru_cache
def get_settings() -> Settings:
    return Settings()
