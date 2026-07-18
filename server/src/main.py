import asyncio
import time
from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from src.cache import JSONCache, get_cache_backend, make_cache_key
from src.config import get_settings
from src.exceptions import NoResultsError, register_exception_handlers
from src.logging_config import get_logger, new_request_id, reset_request_id, set_request_id, setup_logging
from src.rate_limiter import RateLimiter, RateLimitSettings
from src.schemas import MovieRecommendation, RecommendationRequest, RecommendationResponse
from src.services.llm_service import LLMService
from src.services.tmdb_client import TMDBClient
from src.services.vector_db import VectorDB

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


@lru_cache
def get_llm_service() -> LLMService:
    return LLMService(settings, cache=json_cache)


@lru_cache
def get_vector_db() -> VectorDB:
    return VectorDB(settings)


@lru_cache
def get_tmdb_client() -> TMDBClient:
    return TMDBClient(settings, cache=json_cache)


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    for getter in (get_llm_service, get_vector_db, get_tmdb_client):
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


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    """Tags every request with a correlation id (returned as X-Request-ID and
    threaded through every log line via logging_config's contextvar) and logs
    method/path/status/latency for every request without needing per-route
    boilerplate."""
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


async def rate_limit_dependency(request: Request):
    """A yield-dependency so the concurrency slot is always released after
    the response is sent (or the request fails), regardless of which code
    path in the handler below returns or raises."""
    slot = await rate_limiter.enforce(request)
    try:
        yield
    finally:
        slot.release()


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


@app.post(
    "/api/recommend",
    response_model=RecommendationResponse,
    dependencies=[Depends(rate_limit_dependency)],
)
async def recommend(
    request: RecommendationRequest,
    llm_service: LLMService = Depends(get_llm_service),
    vector_db: VectorDB = Depends(get_vector_db),
    tmdb_client: TMDBClient = Depends(get_tmdb_client),
) -> RecommendationResponse:
    # Normalize once up front: both the cache key and every downstream
    # embedding/LLM call should see the same clean text, so that "sad movie",
    # "  Sad Movie  ", and "sad movie\n" all hit the same cache entries.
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

    # --- Stage 2: emotion detection + query enhancement ---
    # Both of these are soft stages: llm_service degrades gracefully on its
    # own (neutral emotion / raw query) rather than raising, so no try/except
    # is needed here.
    emotion = request.emotion_signal or await llm_service.analyze_emotion(normalized_query)
    synthesized_query = await llm_service.synthesize_search_query(normalized_query, emotion)

    # --- Stage 3: embedding (hard dependency) ---
    # embed_query raises UpstreamServiceError on failure, which the
    # centralized handler turns into a clean 503 — there's no reasonable
    # fallback for "we couldn't compute a search vector".
    query_vector = await llm_service.embed_query(synthesized_query)

    # --- Stage 4: vector search (hard dependency; vector_db already wraps
    # Qdrant failures into VectorDBUnavailableError) ---
    matches = await vector_db.search(query_vector, request.target_genre, limit=6)

    tmdb_ids = [int(match["payload"].get("tmdb_id") or match["payload"].get("id") or 0) for match in matches]
    tmdb_ids = [movie_id for movie_id in tmdb_ids if movie_id]
    if not tmdb_ids:
        raise NoResultsError()

    # Hydrate from TMDB concurrently. return_exceptions=True means one slow/
    # failing movie can't take down the other five; we log and skip it below.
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
    # Never raises: falls back to the original vector-search order internally
    # if the call fails or returns something that isn't a valid permutation.
    reranked_ids = await llm_service.rerank(request.query, emotion, candidates)
    order_index = {tmdb_id: position for position, tmdb_id in enumerate(reranked_ids)}
    candidates.sort(key=lambda c: order_index.get(c["tmdb_id"], len(reranked_ids)))

    # --- Stage 6: contextual justification ---
    # Run concurrently rather than the original sequential loop (real latency
    # win when there are 6 candidates); llm_service bounds overall Gemini
    # concurrency itself and supplies a templated fallback reason per-item on
    # failure, so one bad generation can't drop an otherwise good match.
    reasons = await asyncio.gather(
        *(
            llm_service.build_vibe_reason(request.query, emotion, movie["title"], movie["overview"])
            for movie in candidates
        )
    )

    movies = [
        MovieRecommendation(**movie, vibe_match_reason=reason)
        for movie, reason in zip(candidates, reasons)
    ]
    response = RecommendationResponse(
        synthesized_query=synthesized_query,
        detected_emotion=emotion,
        results=movies,
    )

    await json_cache.set(cache_key, response.model_dump(), settings.recommendation_cache_ttl_seconds)
    return response
