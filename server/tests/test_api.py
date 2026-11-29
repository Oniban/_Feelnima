"""API + core-logic checks. Run: `pytest tests` (or `python -m tests.test_api` without pytest)."""
import asyncio
import os

# Must be set before importing src.main: keep tests off any real Redis from .env.
os.environ["REDIS_URL"] = ""
os.environ["GLOBAL_RAG_COOLDOWN_SECONDS"] = "0"
os.environ["RATE_LIMIT_DAILY_QUOTA"] = "1000"

from fastapi.testclient import TestClient  # noqa: E402

from src import main  # noqa: E402
from src.cache import InMemoryTTLCache, RedisCache  # noqa: E402
from src.exceptions import RateLimitExceededError  # noqa: E402
from src.rate_limiter import VelocityLimiter  # noqa: E402


class FakeLLM:
    async def synthesize_search_query(self, query, emotion):
        return f"synth:{query}"

    async def rerank(self, query, emotion, candidates):
        return [c["tmdb_id"] for c in reversed(candidates)]

    async def build_vibe_reasons(self, query, emotion, movies):
        return {m["tmdb_id"]: "fits" for m in movies}


class FakeEmbed:
    async def embed_query(self, text):
        return [0.0] * 4


class FakeVectorDB:
    async def search(self, vector, genre, limit):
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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
