"""Caching layer.

Two things get cached, for two different reasons:

1. Final recommendation payloads, keyed by (normalized query, target_genre,
   emotion override) -> the full RecommendationResponse JSON.
   Reason: cost. Every miss costs 1 emotion-detection call, 1 query-synthesis
   call, 1 embedding call, N reason-generation calls, and N TMDB calls.
   TTL is relatively short (default 1h) because "top matches for a mood" is
   allowed to shift as the corpus / trending catalog changes.

2. Query embedding vectors (and emotion-detection results), keyed by the
   cleaned query text alone. Reason: many different users type semantically
   identical or literally identical short queries ("sad movie", "something
   funny"). Embeddings are deterministic for a given input, so it's safe to
   reuse them across users/requests even when the final result cache misses
   (e.g. because target_genre differs). TTL is longer (default 24h).

Backend choice:
  * Single instance / local dev -> in-memory (`InMemoryTTLCache`). Zero
    infra, but state is lost on restart and not shared across replicas.
  * Multiple replicas / real production -> Redis (`RedisCache`). Shared,
    survives restarts, has real TTL support.

`get_cache_backend()` picks the right one based on settings, so the rest of
the app only ever talks to the `CacheBackend` interface.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict
from typing import Any, Optional, Protocol

from src.logging_config import get_logger

logger = get_logger(__name__)


class CacheBackend(Protocol):
    async def get(self, key: str) -> Optional[str]: ...
    async def set(self, key: str, value: str, ttl_seconds: int) -> None: ...
    async def delete(self, key: str) -> None: ...


class InMemoryTTLCache:
    """A simple TTL + LRU cache for single-process deployments.

    - TTL: entries expire lazily (checked on access) rather than via a
      background sweep, which keeps this dependency-free and cheap.
    - LRU bound: without a max size, a cache keyed by arbitrary user query
      text is an easy way to leak memory forever. `max_entries` enforces a
      hard ceiling by evicting the least-recently-used entry.
    - Not shared across processes/replicas: if you run more than one worker
      process or more than one instance behind a load balancer, each will
      have its own cache and hit rates will suffer (though correctness is
      unaffected). Use RedisCache for that case.
    """

    def __init__(self, max_entries: int = 5000):
        self._store: "OrderedDict[str, tuple[float, str]]" = OrderedDict()
        self._max_entries = max_entries

    async def get(self, key: str) -> Optional[str]:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if expires_at < time.monotonic():
            del self._store[key]
            return None
        self._store.move_to_end(key)  # mark as recently used
        return value

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        if key in self._store:
            del self._store[key]
        elif len(self._store) >= self._max_entries:
            self._store.popitem(last=False)  # evict least-recently-used
        self._store[key] = (time.monotonic() + ttl_seconds, value)

    async def delete(self, key: str) -> None:
        self._store.pop(key, None)


class RedisCache:
    """Redis-backed cache for multi-instance production deployments.

    Uses native Redis TTLs (SETEX) rather than reimplementing expiry, so
    entries are cleaned up by Redis itself even if this process never reads
    them again.
    """

    def __init__(self, redis_url: str):
        try:
            from redis.asyncio import Redis  # local import: optional dependency
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise RuntimeError(
                "REDIS_URL is configured but the 'redis' package is not installed. "
                "Install it with `pip install redis` to use RedisCache."
            ) from exc
        self._client = Redis.from_url(redis_url, decode_responses=True)

    async def get(self, key: str) -> Optional[str]:
        try:
            return await self._client.get(key)
        except Exception:
            # A cache backend hiccup should degrade to "cache miss", not
            # take down the whole request.
            logger.warning("Redis GET failed for key=%s; treating as cache miss", key, exc_info=True)
            return None

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        try:
            await self._client.set(key, value, ex=ttl_seconds)
        except Exception:
            logger.warning("Redis SET failed for key=%s; continuing without caching", key, exc_info=True)

    async def delete(self, key: str) -> None:
        try:
            await self._client.delete(key)
        except Exception:
            logger.warning("Redis DELETE failed for key=%s", key, exc_info=True)


def get_cache_backend(redis_url: str, max_entries: int = 5000) -> CacheBackend:
    if redis_url:
        logger.info("Using Redis cache backend")
        return RedisCache(redis_url)
    logger.warning(
        "No REDIS_URL configured; falling back to in-memory cache. "
        "This is fine for local dev but will NOT be shared across multiple "
        "instances/replicas in production."
    )
    return InMemoryTTLCache(max_entries=max_entries)


def make_cache_key(namespace: str, *parts: str) -> str:
    """Build a fixed-length, collision-resistant cache key from arbitrary
    (possibly long, possibly user-supplied) text parts."""
    normalized = "\x1f".join(p.strip().lower() for p in parts)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return f"{namespace}:{digest}"


class JSONCache:
    """Thin convenience wrapper around a CacheBackend for JSON-serializable
    payloads, so call sites don't repeat json.dumps/json.loads + try/except."""

    def __init__(self, backend: CacheBackend):
        self._backend = backend

    async def get(self, key: str) -> Optional[Any]:
        raw = await self._backend.get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            logger.warning("Corrupt cache entry for key=%s; ignoring", key)
            return None

    async def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        await self._backend.set(key, json.dumps(value), ttl_seconds)

    async def delete(self, key: str) -> None:
        await self._backend.delete(key)
