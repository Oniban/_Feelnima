import asyncio
import time
from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from src.cache import JSONCache, get_cache_backend, make_cache_key
from src.config import get_settings
from src.exceptions import NoResultsError, RateLimitExceededError, register_exception_handlers
from src.logging_config import get_logger, new_request_id, reset_request_id, set_request_id, setup_logging
from src.rate_limiter import RateLimiter, RateLimitSettings
from src.schemas import EmotionSignal, MovieRecommendation, RecommendationRequest, RecommendationResponse
from src.services.embedding_service import EmbeddingService
from src.services.llm_service import LLMService
from src.services.tmdb_client import TMDBClient
from src.services.vector_db import VectorDB

# Used when the client doesn't supply emotion_signal
_NEUTRAL_EMOTION = EmotionSignal(primary_emotion="neutral", intensity=0.5)

settings = get_settings()
setup_logging(settings.log_level)
logger = get_logger(__name__)

cache_backend = get_cache_backend(settings.redis_url, settings.in_memory_cache_max_entries)
json_cache = JSONCache(cache_backend)

rate_limiter = RateLimiter(
    cache_backend,
    RateLimitSettings(
        concurrency_limit=settings.rate_limit_concurrency,
        velocity_max_requests=settings.rate_limit_velocity_max_requests,
        velocity_window_seconds=settings.rate_limit_velocity_window_seconds,
        daily_quota=settings.rate_limit_daily_quota,
        trust_proxy_headers=settings.trust_proxy_headers,
    ),
)

GLOBAL_RAG_BUDGET_KEY = "ratelimit:global:rag_budget"


@lru_cache
def get_llm_service() -> LLMService:
    return LLMService(settings, cache_backend=cache_backend)


@lru_cache
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService(settings)


@lru_cache
def get_vector_db() -> VectorDB:
    return VectorDB(settings)


@lru_cache
def get_tmdb_client() -> TMDBClient:
    return TMDBClient(settings, cache=json_cache)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        get_embedding_service()
    except Exception as exc:
        logger.warning("Embedding service warmup failed at startup: %s", exc)
    yield
    for getter in (get_llm_service, get_embedding_service, get_vector_db, get_tmdb_client):
        if getter.cache_info().currsize:
            await getter().aclose()


app = FastAPI(title="FeelNima RAG Recommendation API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_exception_handlers(app)

#Tags every request with a correlation id and logs method/path/status/latency for every request without needing per-route boilerplate.
@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    request_id = new_request_id()
    token = set_request_id(request_id)
    start = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        reset_request_id(token)
        raise
    reset_request_id(token)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "%s %s -> %d (%.1fms)",
        request.method,
        request.url.path,
        response.status_code,
        (time.monotonic() - start) * 1000,
    )
    return response

# Concurrency slot is always released afterthe response is sent (or the request fails)
async def rate_limit_dependency(request: Request):
    slot = await rate_limiter.enforce(request)
    try:
        yield
    finally:
        slot.release()


async def enforce_global_rag_budget() -> None:
    cooldown_seconds = settings.global_rag_cooldown_seconds
    if cooldown_seconds <= 0:
        return

    now = time.time()
    allowed_at = now + cooldown_seconds
    acquired = await cache_backend.set_if_absent(
        GLOBAL_RAG_BUDGET_KEY,
        str(allowed_at),
        cooldown_seconds,
    )
    if acquired:
        return

    raw_allowed_at = await cache_backend.get(GLOBAL_RAG_BUDGET_KEY)
    retry_after = cooldown_seconds
    if raw_allowed_at is not None:
        try:
            retry_after = max(1, round(float(raw_allowed_at) - now))
        except ValueError:
            retry_after = cooldown_seconds

    raise RateLimitExceededError(
        public_message=(
            "RAG Mode is cooling down to protect the shared Gemini free-tier budget. "
            f"Please try again in about {retry_after}s."
        ),
        retry_after=retry_after,
        log_message=f"global RAG budget active; retry_after={retry_after}s",
    )


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "environment": settings.fastapi_env,
        "qdrant_configured": bool(settings.qdrant_host and settings.qdrant_api_key),
        "tmdb_configured": bool(settings.tmdb_credential),
        "gemini_configured": bool(settings.gemini_api_key),
        "cache_backend": "redis" if settings.redis_url else "in-memory",
    }


@app.get("/api/status")
async def status() -> dict:
    rate_limited_until = await cache_backend.get("llm:gemini_rate_limited_until")
    is_rate_limited = rate_limited_until is not None
    global_rag_allowed_at = await cache_backend.get(GLOBAL_RAG_BUDGET_KEY)
    global_rag_retry_after = None
    if global_rag_allowed_at is not None:
        try:
            global_rag_retry_after = max(1, round(float(global_rag_allowed_at) - time.time()))
        except ValueError:
            global_rag_retry_after = settings.global_rag_cooldown_seconds
    gemini_configured = bool(settings.gemini_api_key)
    return {
        "gemini_available": gemini_configured and not is_rate_limited and global_rag_retry_after is None,
        "is_rate_limited": is_rate_limited,
        "rate_limited_until": rate_limited_until,
        "global_rag_retry_after": global_rag_retry_after,
        "gemini_configured": gemini_configured,
        "qdrant_configured": bool(settings.qdrant_host and settings.qdrant_api_key),
        "tmdb_configured": bool(settings.tmdb_credential),
    }



@app.post(
    "/api/recommend",
    response_model=RecommendationResponse,
    dependencies=[Depends(rate_limit_dependency)],
)
async def recommend(
    request: RecommendationRequest,
    llm_service: LLMService = Depends(get_llm_service),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    vector_db: VectorDB = Depends(get_vector_db),
    tmdb_client: TMDBClient = Depends(get_tmdb_client),
) -> RecommendationResponse:
    # Normalizes text
    normalized_query = " ".join(request.query.split())
    genre_key = (request.target_genre or "").strip().lower()
    emotion_override_key = (
        f"{request.emotion_signal.primary_emotion}:{request.emotion_signal.intensity}"
        if request.emotion_signal
        else ""
    )
    cache_key = make_cache_key("recommendation", normalized_query, genre_key, emotion_override_key)

    cached = await json_cache.get(cache_key)
    if cached is not None:
        logger.info("Recommendation cache hit")
        return RecommendationResponse(**cached)

    # Check Gemini rate-limit circuit breaker
    rate_limited_until = await cache_backend.get("llm:gemini_rate_limited_until")
    if rate_limited_until is not None:
        logger.warning("Gemini rate limit circuit breaker active; failing fast")
        raise RateLimitExceededError(
            public_message="We've hit our AI provider's free-tier limit — try again in about a minute.",
            retry_after=60.0,
            log_message="Circuit breaker active: Gemini rate limit flag set in cache",
        )

    await enforce_global_rag_budget()

    # --- Stage 2: mood + query enhancement ---
    emotion = request.emotion_signal or _NEUTRAL_EMOTION
    synthesized_query = await llm_service.synthesize_search_query(normalized_query, emotion)

    # --- Stage 3: embedding ---
    query_vector = await embedding_service.embed_query(synthesized_query)

    # --- Stage 4: vector search ---
    matches = await vector_db.search(query_vector, request.target_genre, limit=settings.vector_search_limit)

    tmdb_ids = [int(match["payload"].get("tmdb_id") or match["payload"].get("id") or 0) for match in matches]
    tmdb_ids = [movie_id for movie_id in tmdb_ids if movie_id]
    if not tmdb_ids:
        raise NoResultsError()

    # Hydrate from TMDB concurrently..
    hydrated = await asyncio.gather(
        *(tmdb_client.fetch_movie(movie_id) for movie_id in tmdb_ids),
        return_exceptions=True,
    )

    candidates: list[dict] = []
    for raw, movie_id in zip(hydrated, tmdb_ids):
        if isinstance(raw, BaseException):
            logger.warning("Skipping tmdb_id=%s after hydration failure: %s", movie_id, raw)
            continue
        if not isinstance(raw, dict):
            continue
        candidates.append(tmdb_client.normalize_movie(raw))

    if not candidates:
        raise NoResultsError()

    # --- Stage 5: LLM reranking ---
    reranked_ids = await llm_service.rerank(request.query, emotion, candidates)
    order_index = {tmdb_id: position for position, tmdb_id in enumerate(reranked_ids)}
    candidates.sort(key=lambda c: order_index.get(c["tmdb_id"], len(reranked_ids)))

    # --- Stage 6: Contextual justification (single batched Gemini call for top N candidates) ---
    top_candidates = candidates[: settings.vibe_reason_top_n]
    reason_map = await llm_service.build_vibe_reasons(request.query, emotion, top_candidates)

    movies = [
        MovieRecommendation(
            **movie,
            vibe_match_reason=reason_map.get(movie["tmdb_id"]),
        )
        for movie in candidates
    ]
    response = RecommendationResponse(
        synthesized_query=synthesized_query,
        detected_emotion=emotion,
        results=movies,
    )

    await json_cache.set(cache_key, response.model_dump(), settings.recommendation_cache_ttl_seconds)
    return response
