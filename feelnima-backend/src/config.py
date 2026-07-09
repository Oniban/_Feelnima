from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    fastapi_env: str = "development"
    port: int = 8000
    frontend_origins: str = "http://localhost:3000"

    tmdb_api_read_access_token: str = ""
    qdrant_host: str = ""
    qdrant_api_key: str = ""
    qdrant_collection: str = "movies_corpus"

    gemini_api_key: str = ""
    embedding_model_id: str = "gemini-embedding-2"
    llm_model_id: str = "gemini-3.5-flash"
    embedding_dimensions: int = Field(default=768, ge=128, le=3072)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
