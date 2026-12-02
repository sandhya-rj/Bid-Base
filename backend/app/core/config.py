"""Typed application settings for Bid Base backend."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_NAME: str = "Bid Base"
    API_V1_PREFIX: str = "/api/v1"

    POSTGRES_USER: str = "bidbase"
    POSTGRES_PASSWORD: str = "bidbase_dev_change_me"
    POSTGRES_DB: str = "bidbase"
    DATABASE_URL: str = (
        "postgresql+asyncpg://bidbase:bidbase_dev_change_me@localhost:5432/bidbase"
    )

    REDIS_URL: str = "redis://localhost:6379/0"

    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "bidbase_neo4j_dev"

    JWT_SECRET_KEY: str = "change-me-in-production-min-32-chars"
    VAULT_ENCRYPTION_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    SAM_GOV_API_KEY: str = ""
    SAM_GOV_API_BASE_URL: str = "https://api.sam.gov/opportunities/v2/search"
    SAM_GOV_BULK_CSV_URL: str = (
        "https://s3.amazonaws.com/falextracts/Contract%20Opportunities/datagov/ContractOpportunitiesFullCSV.csv"
    )

    LLM_PROVIDER: str = "none"
    OPENAI_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    LLM_MODEL: str = "gpt-4o-mini"

    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    RERANKER_MODEL: str = "BAAI/bge-reranker-v2-m3"
    ENABLE_LOCAL_TRANSFORMERS: bool = False

    STORAGE_ROOT: str = "./storage"

    OTEL_SERVICE_NAME: str = "bidbase-backend"
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""

    NEXT_PUBLIC_API_URL: str = "http://localhost:8000"


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
