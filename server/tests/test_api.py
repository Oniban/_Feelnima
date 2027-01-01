"""API + core-logic checks. Run: `pytest tests` (or `python -m tests.test_api` without pytest)."""
import asyncio
import os
import time

# Must be set before importing src.main: keep tests off any real Redis from .env.
os.environ["REDIS_URL"] = ""
os.environ["GLOBAL_RAG_COOLDOWN_SECONDS"] = "0"
os.environ["RATE_LIMIT_DAILY_QUOTA"] = "1000"
os.environ["RATE_LIMIT_VELOCITY_MAX_REQUESTS"] = "1000"

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src import main  # noqa: E402
from src.cache import InMemoryTTLCache, RedisCache  # noqa: E402
from src.exceptions import RateLimitExceededError  # noqa: E402
from src.rate_limiter import DailyQuota, VelocityLimiter  # noqa: E402
from src.services import llm_service  # noqa: E402


class FakeLLM:
    async def synthesize_search_query(self, query, emotion):
        return f"synth:{query}"

    async def rerank(self, query, emotion, candidates):
        return [c["tmdb_id"] for c in reversed(candidates)]

    async def build_vibe_reasons(self, query, emotion, movies):
        return {m["tmdb_id"]: "fits" for m in movies}


class FakeEmbed:
    async def embed_query(self, text):
        return [0.0] * 4, None


class FakeVectorDB:
    async def search(self, vector, genre, limit, mode="dense"):
        return [{"payload": {"tmdb_id": 1}}, {"payload": {"tmdb_id": 2}}]


class FakeTMDB:
    async def fetch_movie(self, movie_id):
        return {"id": movie_id, "title": f"Movie {movie_id}", "genres": [{"name": "Drama"}]}

    normalize_movie = staticmethod(main.TMDBClient.normalize_movie)


main.app.dependency_overrides = {
    main.get_llm_service: FakeLLM,
    main.get_embedding_service: FakeEmbed,
    main.get_vector_db: FakeVectorDB,
    main.get_tmdb_client: FakeTMDB,
}
client = TestClient(main.app)


def test_recommend_pipeline_reranks_and_attaches_reasons():
    resp = client.post("/api/recommend", json={"query": "  rainy   mystery  "})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["synthesized_query"] == "synth:rainy mystery"
    assert [m["tmdb_id"] for m in body["results"]] == [2, 1]
    assert all(m["vibe_match_reason"] == "fits" for m in body["results"])
    assert resp.headers["X-Request-ID"]


def test_query_validation_rejects_blank_and_oversized():
    assert client.post("/api/recommend", json={"query": "   "}).status_code == 422
    assert client.post("/api/recommend", json={"query": "x" * 1201}).status_code == 422


def test_status_reports_numeric_gemini_retry_after():
    asyncio.run(main.cache_backend.set("llm:gemini_rate_limited_until", str(__import__("time").time() + 30), 30))
    try:
        body = client.get("/api/status").json()
        assert body["is_rate_limited"] is True and body["gemini_available"] is False
        assert 25 <= body["gemini_retry_after"] <= 30
    finally:
        asyncio.run(main.cache_backend.delete("llm:gemini_rate_limited_until"))


def test_set_if_absent_in_memory():
    async def run():
        cache = InMemoryTTLCache()
        assert await cache.set_if_absent("k", "v", 60) is True
        assert await cache.set_if_absent("k", "v", 60) is False
    asyncio.run(run())


def test_redis_set_if_absent_fails_open():
    class BrokenRedis:
        async def set(self, *args, **kwargs):
            raise ConnectionError("redis down")

    cache = RedisCache.__new__(RedisCache)
    cache._client = BrokenRedis()
    assert asyncio.run(cache.set_if_absent("k", "v", 60)) is True


def test_velocity_limiter_blocks_after_burst():
    async def run():
        limiter = VelocityLimiter(InMemoryTTLCache(), max_requests=2, window_seconds=60)
        await limiter.check("ip")
        await limiter.check("ip")
        try:
            await limiter.check("ip")
        except RateLimitExceededError:
            return
        raise AssertionError("third request should have been rate limited")
    asyncio.run(run())


def test_stream_emits_stages_results_reasons_done():
    resp = client.post("/api/recommend/stream", json={"query": "stream me a heist"})
    assert resp.status_code == 200 and resp.headers["content-type"].startswith("text/event-stream")
    events = [block.split("\n")[0].removeprefix("event: ") for block in resp.text.strip().split("\n\n")]
    assert events == ["stage", "meta", "stage", "stage", "results", "reasons", "done"], events
    # Second call is a cache hit: no stage events, reasons already attached to results.
    cached = client.post("/api/recommend/stream", json={"query": "stream me a heist"}).text
    assert "event: stage" not in cached and '"vibe_match_reason": "fits"' in cached


def test_feedback_moves_movie_up_and_dedupes_votes():
    body = {"tmdb_id": 1, "emotion": "neutral", "vote": 1}
    assert client.post("/api/feedback", json=body).json() == {"counted": True}
    assert client.post("/api/feedback", json=body).json() == {"counted": False}  # same client, same movie
    assert client.post("/api/feedback", json={**body, "vote": 0}).status_code == 422
    # The fake reranker puts movie 2 first; one upvote for movie 1 should lift it above.
    resp = client.post("/api/recommend", json={"query": "feedback check"})
    assert [m["tmdb_id"] for m in resp.json()["results"]] == [1, 2]


def test_daily_quota_is_atomic_under_concurrency():
    async def run():
        quota = DailyQuota(InMemoryTTLCache(), daily_limit=3)
        results = await asyncio.gather(*(quota.check_and_increment("ip") for _ in range(10)), return_exceptions=True)
        assert sum(r is None for r in results) == 3
    asyncio.run(run())


def test_stream_sends_keepalive_while_a_stage_is_slow():
    class SlowLLM(FakeLLM):
        async def synthesize_search_query(self, query, emotion):
            await asyncio.sleep(0.3)
            return f"synth:{query}"

    main.app.dependency_overrides[main.get_llm_service] = SlowLLM
    old, main.SSE_KEEPALIVE_SECONDS = main.SSE_KEEPALIVE_SECONDS, 0.05
    try:
        text = client.post("/api/recommend/stream", json={"query": "slow upstream"}).text
    finally:
        main.SSE_KEEPALIVE_SECONDS = old
        main.app.dependency_overrides[main.get_llm_service] = FakeLLM
    assert ": keepalive" in text and text.rstrip().endswith("data: {}")  # still finishes with `done`


def test_gemini_call_gives_up_at_deadline_and_still_trips_breaker():
    async def run():
        cache = InMemoryTTLCache()
        llm = llm_service.LLMService(main.settings.model_copy(update={"gemini_api_key": "test"}), cache)
        await llm._client.aclose()

        async def upstream(request):
            return httpx.Response(429, headers={"retry-after": "45"})

        llm._client = httpx.AsyncClient(transport=httpx.MockTransport(upstream))
        start = time.monotonic()
        emotion = main.EmotionSignal(primary_emotion="joy", intensity=0.5)
        assert await llm.synthesize_search_query("heist", emotion) == "heist (joy mood)"
        assert time.monotonic() - start < 5  # didn't sleep through the 45s Retry-After
        assert await cache.get("llm:gemini_rate_limited_until") is not None
        await llm.aclose()
    asyncio.run(run())


def test_slow_gemini_falls_back_within_the_configured_deadline():
    async def run():
        settings = main.settings.model_copy(update={"gemini_api_key": "test", "gemini_timeout_seconds": 0.05})
        llm = llm_service.LLMService(settings)
        await llm._client.aclose()

        async def upstream(request):
            await asyncio.sleep(1)
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "late answer"}]}}]})

        llm._client = httpx.AsyncClient(transport=httpx.MockTransport(upstream))
        try:
            emotion = main.EmotionSignal(primary_emotion="joy", intensity=0.5)
            async with asyncio.timeout(0.5):
                assert await llm.synthesize_search_query("heist", emotion) == "heist (joy mood)"
        finally:
            await llm.aclose()

    asyncio.run(run())


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
