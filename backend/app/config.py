from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # App
    APP_NAME: str = "MachGRC"
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"
    SECRET_KEY: str = "change-me-in-production"
    CORS_ORIGINS: str = "http://localhost:3000"

    # Dev-only: skip Keycloak and act as a seeded platform admin. Ignored unless APP_ENV=development.
    DEV_AUTH_BYPASS: bool = False

    # Database — defaults to SQLite for local dev, use postgresql+asyncpg://... for production
    DATABASE_URL: str = "sqlite+aiosqlite:///./machgrc.db"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Keycloak
    KEYCLOAK_URL: str = "http://localhost:8080"
    KEYCLOAK_REALM: str = "machgrc"
    KEYCLOAK_CLIENT_ID: str = "machgrc-api"
    KEYCLOAK_CLIENT_SECRET: str = ""
    KEYCLOAK_WEB_CLIENT_ID: str = "machgrc-web"

    # MinIO (legacy evidence/object endpoints)
    MINIO_URL: str = "http://localhost:9000"
    MINIO_ROOT_USER: str = "machgrc"
    MINIO_ROOT_PASSWORD: str = ""
    MINIO_BUCKET: str = "machgrc-evidence"

    # Local file store for imported documents and generated deliverables
    FILESTORE_DIR: str = "./data/files"
    MAX_UPLOAD_MB: int = 50
    MAX_PDF_PAGES: int = 400

    # Document analysis
    OCR_ENABLED: bool = True
    OCR_LANG: str = "eng"
    MAPPING_MIN_SCORE: float = 0.22
    MAPPING_MAX_PER_DOCUMENT: int = 40
    USE_LLM_MAPPING: bool = True

    # Evidence collectors must never fabricate data unless explicitly allowed (demo/dev only)
    ALLOW_MOCK_COLLECTORS: bool = False

    # LiteLLM
    LITELLM_MODEL: str = "gpt-4o-mini"
    OPENAI_API_KEY: str = ""

    # Prowler
    PROWLER_OUTPUT_DIR: str = "/tmp/prowler-output"
    PROWLER_TIMEOUT_SECONDS: int = 3600

    # SMTP email
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "notifications@machgrc.local"
    SMTP_USE_TLS: bool = True

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",")]

    @property
    def llm_available(self) -> bool:
        return bool(self.OPENAI_API_KEY) and self.USE_LLM_MAPPING

    @property
    def dev_auth_bypass_active(self) -> bool:
        return self.DEV_AUTH_BYPASS and self.APP_ENV == "development"

    model_config = {"env_file": ".env", "extra": "ignore"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
