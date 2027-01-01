from functools import lru_cache
from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    fastapi_env: str = "development"
    port: int = 8000
    frontend_origins: str = "http://localhost:3000"

    tmdb_api_read_access_token: str = ""
    tmdb_api_key: str = ""
    qdrant_host: str = ""
    qdrant_api_key: str = ""
    qdrant_collection: str = "movies_hybrid"

    gemini_api_key: str = ""

    llm_model_id: str = "gemini-3.5-flash-lite"
    vector_search_limit: int = 20
    # "dense" won the retrieval sweep (scripts/tune_retrieval.py): BM25 lowered
    # nDCG@10 at every fusion weight on raw queries. BM25 stays indexed so
    # "hybrid" can be re-tested on Gemini-synthesized queries.
    retrieval_mode: Literal["dense", "hybrid", "sparse"] = "dense"
    embedding_dimensions: int = Field(default=768, ge=128, le=3072)
    local_embedding_model_id: str = "BAAI/bge-base-en-v1.5"
    embedding_use_gpu: bool = False
    vibe_reason_top_n: int = 9

    #  Ingestion (stage 1)
    tmdb_min_popularity: float = 10.0
    tmdb_max_ids: int = 1000
    # TMDB's CDN enforces ~40-50 req/s and ~20 concurrent connections per IP.
    tmdb_max_concurrency: int = 15
    gemini_max_concurrency: int = 10
    gemini_timeout_seconds: float = Field(default=5.0, gt=0)

    #  Caching
    # If redis_url is empty, an in-memory cache is used instead
    redis_url: str = ""
    recommendation_cache_ttl_seconds: int = 3600
    embedding_cache_ttl_seconds: int = 86400
    tmdb_movie_cache_ttl_seconds: int = 86400
    in_memory_cache_max_entries: int = 5000

    #  Rate limiting
    rate_limit_concurrency: int = Field(default=10, description="Max concurrent /api/recommend pipelines per instance")
    rate_limit_velocity_max_requests: int = Field(default=5, description="Max requests per client per velocity window")
    rate_limit_velocity_window_seconds: int = 10
    rate_limit_daily_quota: int = Field(default=50, description="Max requests per client per UTC day")
    global_rag_cooldown_seconds: int = Field(
        default=75,
        ge=0,
        description="Minimum seconds between uncached RAG requests across all clients",
    )
    # Only enable this if you know your deployment sits behind a reverse
    # proxy/load balancer that itself sets (and cannot be spoofed on) the
    # X-Forwarded-For header
    trust_proxy_headers: bool = False

    #  Logging
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]

    @property
    def tmdb_credential(self) -> str:
        """v4 read token or v3 API key (whichever is set)."""
        return (self.tmdb_api_read_access_token or self.tmdb_api_key).strip()


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton (safe to call from any module)."""
    return Settings()
