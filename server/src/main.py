import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from src.cache import JSONCache, get_cache_backend, make_cache_key
from src.config import get_settings
from src.exceptions import AppError, NoResultsError, RateLimitExceededError, register_exception_handlers
from src.feedback import apply_feedback, record_vote
from src.logging_config import (
    get_logger,
    get_request_id,
    new_request_id,
    reset_request_id,
    set_request_id,
    setup_logging,
)
from src.rate_limiter import RateLimiter, RateLimitSettings, VelocityLimiter, client_identifier
from src.schemas import (
    EmotionSignal,
    FeedbackRequest,
    MovieRecommendation,
    RecommendationRequest,
    RecommendationResponse,
)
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

# One vote every few seconds is plenty for a human; this just stops scripted spam.
feedback_limiter = VelocityLimiter(cache_backend, max_requests=20, window_seconds=60)

GLOBAL_RAG_BUDGET_KEY = "ratelimit:global:rag_budget"

#  Metrics (scraped from /metrics by Prometheus)
STAGE_SECONDS = Histogram(
    "feelnima_stage_seconds",
    "Latency of each recommendation pipeline stage",
    ["stage"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 4, 8, 15, 30),
)
CACHE_LOOKUPS = Counter("feelnima_recommendation_cache_total", "Recommendation cache lookups", ["result"])
HTTP_SECONDS = Histogram("feelnima_http_request_seconds", "HTTP request latency", ["method", "route", "status"])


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
    # On an unhandled exception the id is deliberately left set, so the outer
    # 500 handler (which runs after this middleware) can still report it.
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    elapsed = time.monotonic() - start
    # Label by route template (not raw path) so ids in URLs can't blow up cardinality.
    route = getattr(request.scope.get("route"), "path", "unmatched")
    HTTP_SECONDS.labels(request.method, route, str(response.status_code)).observe(elapsed)
    logger.info(
        "%s %s -> %d (%.1fms)",
        request.method,
        request.url.path,
        response.status_code,
        elapsed * 1000,
    )
    reset_request_id(token)
    return response


def _seconds_until(raw_timestamp: str | None) -> int | None:
    """Seconds until a cached epoch timestamp, or None if absent/unparseable."""
    if raw_timestamp is None:
        return None
    try:
        return max(1, round(float(raw_timestamp) - time.time()))
    except ValueError:
        return None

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

    retry_after = _seconds_until(await cache_backend.get(GLOBAL_RAG_BUDGET_KEY)) or cooldown_seconds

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
    raw_rate_limited_until = await cache_backend.get("llm:gemini_rate_limited_until")
    is_rate_limited = raw_rate_limited_until is not None
    global_rag_retry_after = _seconds_until(await cache_backend.get(GLOBAL_RAG_BUDGET_KEY))
    gemini_configured = bool(settings.gemini_api_key)
    return {
        "gemini_available": gemini_configured and not is_rate_limited and global_rag_retry_after is None,
        "is_rate_limited": is_rate_limited,
        "gemini_retry_after": _seconds_until(raw_rate_limited_until),
        "global_rag_retry_after": global_rag_retry_after,
        "gemini_configured": gemini_configured,
        "qdrant_configured": bool(settings.qdrant_host and settings.qdrant_api_key),
        "tmdb_configured": bool(settings.tmdb_credential),
    }



@app.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    # ponytail: unauthenticated; put it behind the private network / proxy auth in production.
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


Event = tuple[str, Any]


async def recommendation_events(
    request: RecommendationRequest,
    llm_service: LLMService,
    embedding_service: EmbeddingService,
    vector_db: VectorDB,
    tmdb_client: TMDBClient,
) -> AsyncIterator[Event]:
    """The whole RAG pipeline as a stream of (event, payload) pairs:

    stage* -> meta (synthesized query) -> results (ranked movies) ->
    reasons (one-line justifications) -> done (full RecommendationResponse).

    /api/recommend consumes it to the end; /api/recommend/stream forwards each
    event as Server-Sent Events so the UI can render movies before the (slow)
    reasons call finishes.
    """
    normalized_query = " ".join(request.query.split())
    genre_key = (request.target_genre or "").strip().lower()
    emotion = request.emotion_signal or _NEUTRAL_EMOTION
    emotion_key = emotion.primary_emotion.strip().lower()
    emotion_override_key = f"{emotion.primary_emotion}:{emotion.intensity}" if request.emotion_signal else ""
    cache_key = make_cache_key("recommendation", normalized_query, genre_key, emotion_override_key)

    cached = await json_cache.get(cache_key)
    if cached is not None:
        CACHE_LOOKUPS.labels("hit").inc()
        logger.info("Recommendation cache hit")
        response = RecommendationResponse(**cached)
        ranked = await apply_feedback(cache_backend, emotion_key, [m.model_dump() for m in response.results])
        response.results = [MovieRecommendation(**m) for m in ranked]
        yield "meta", {"synthesized_query": response.synthesized_query, "detected_emotion": emotion.model_dump()}
        yield "results", {"results": ranked}
        yield "done", response
        return
    CACHE_LOOKUPS.labels("miss").inc()

    # Check Gemini rate-limit circuit breaker
    rate_limited_until = await cache_backend.get("llm:gemini_rate_limited_until")
    if rate_limited_until is not None:
        logger.warning("Gemini rate limit circuit breaker active; failing fast")
        raise RateLimitExceededError(
            public_message="We've hit our AI provider's free-tier limit — try again in about a minute.",
            retry_after=_seconds_until(rate_limited_until) or 60,
            log_message="Circuit breaker active: Gemini rate limit flag set in cache",
        )

    await enforce_global_rag_budget()
    yield "stage", {"stage": "synthesizing"}

    # --- Stage 2: mood + query enhancement ---
    with STAGE_SECONDS.labels("synthesize").time():
        synthesized_query = await llm_service.synthesize_search_query(normalized_query, emotion)
    yield "meta", {"synthesized_query": synthesized_query, "detected_emotion": emotion.model_dump()}
    yield "stage", {"stage": "searching"}

    # --- Stages 3-4: embedding + vector search (dense by default; see RETRIEVAL_MODE) ---
    with STAGE_SECONDS.labels("embed").time():
        query_vectors = await embedding_service.embed_query(synthesized_query)
    with STAGE_SECONDS.labels("search").time():
        matches = await vector_db.search(
            query_vectors, request.target_genre, limit=settings.vector_search_limit, mode=settings.retrieval_mode
        )

    tmdb_ids = [int(match["payload"].get("tmdb_id") or match["payload"].get("id") or 0) for match in matches]
    tmdb_ids = [movie_id for movie_id in tmdb_ids if movie_id]
    if not tmdb_ids:
        raise NoResultsError()

    # Hydrate from TMDB concurrently..
    with STAGE_SECONDS.labels("hydrate").time():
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

    # --- Stage 5: LLM reranking, then user feedback nudges ---
    yield "stage", {"stage": "ranking"}
    with STAGE_SECONDS.labels("rerank").time():
        reranked_ids = await llm_service.rerank(request.query, emotion, candidates)
    order_index = {tmdb_id: position for position, tmdb_id in enumerate(reranked_ids)}
    candidates.sort(key=lambda c: order_index.get(c["tmdb_id"], len(reranked_ids)))
    ranked = await apply_feedback(cache_backend, emotion_key, candidates)
    yield "results", {"results": ranked}

    # --- Stage 6: Contextual justification (single batched Gemini call for top N candidates) ---
    with STAGE_SECONDS.labels("reasons").time():
        reason_map = await llm_service.build_vibe_reasons(request.query, emotion, ranked[: settings.vibe_reason_top_n])
    yield "reasons", {"reasons": {str(tmdb_id): reason for tmdb_id, reason in reason_map.items()}}

    def build(movies: list[dict]) -> RecommendationResponse:
        return RecommendationResponse(
            synthesized_query=synthesized_query,
            detected_emotion=emotion,
            results=[MovieRecommendation(**m, vibe_match_reason=reason_map.get(m["tmdb_id"])) for m in movies],
        )

    # Cache the LLM order (pre-feedback): feedback is re-applied on every serve,
    # so caching the adjusted order would count the same votes twice.
    await json_cache.set(cache_key, build(candidates).model_dump(), settings.recommendation_cache_ttl_seconds)
    yield "done", build(ranked)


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
    async for event, payload in recommendation_events(request, llm_service, embedding_service, vector_db, tmdb_client):
        if event == "done":
            return payload
    raise RuntimeError("recommendation pipeline ended without a result")


SSE_KEEPALIVE_SECONDS = 15


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.post("/api/recommend/stream")
async def recommend_stream(
    body: RecommendationRequest,
    request: Request,
    llm_service: LLMService = Depends(get_llm_service),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    vector_db: VectorDB = Depends(get_vector_db),
    tmdb_client: TMDBClient = Depends(get_tmdb_client),
) -> StreamingResponse:
    """Same pipeline as /api/recommend, streamed as Server-Sent Events."""
    # Rate limiting is done here rather than as a yield-dependency: on this
    # FastAPI version those exit before a streaming body finishes, which would
    # release the concurrency slot while the pipeline is still running.
    slot = await rate_limiter.enforce(request)
    events = recommendation_events(body, llm_service, embedding_service, vector_db, tmdb_client)
    try:
        # Pull the first event now so cooldown / circuit-breaker errors still
        # get a real 429 status instead of an in-stream error.
        first = await anext(events)
    except BaseException:
        slot.release()
        raise
    request_id = get_request_id()

    async def body_iter() -> AsyncIterator[str]:
        set_request_id(request_id)  # the middleware has already returned by now
        pending: asyncio.Task | None = None
        try:
            name, payload = first
            while True:
                yield _sse(name, {} if name == "done" else payload)
                if name == "done":
                    return
                # A slow Gemini call can leave the stream silent for 30s+, and
                # proxies (Next's dev proxy, nginx, cloud LBs) drop idle
                # connections around 30-60s. Send an SSE comment every 15s.
                pending = asyncio.ensure_future(anext(events))
                while not (await asyncio.wait({pending}, timeout=SSE_KEEPALIVE_SECONDS))[0]:
                    yield ": keepalive\n\n"
                name, payload = pending.result()
                pending = None
        except AppError as exc:
            logger.warning("Stream failed: %s", exc.log_message)
            yield _sse("error", {"error": exc.public_message, "status": exc.status_code})
        except Exception:
            logger.exception("Unhandled error in recommendation stream")
            yield _sse("error", {"error": "An unexpected error occurred.", "status": 500})
        finally:
            if pending is not None:  # client went away mid-stage: stop the pipeline
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
            await events.aclose()
            slot.release()

    return StreamingResponse(
        body_iter(),
        media_type="text/event-stream",
        # no-transform stops proxies (and Next's gzip) from buffering the stream.
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@app.post("/api/feedback")
async def feedback(body: FeedbackRequest, request: Request) -> dict:
    client_id = client_identifier(request, settings.trust_proxy_headers)
    await feedback_limiter.check(f"feedback:{client_id}")
    try:
        counted = await record_vote(cache_backend, client_id, body.emotion, body.tmdb_id, body.vote)
    except Exception:
        logger.warning("Could not record feedback", exc_info=True)
        counted = False
    return {"counted": counted}
