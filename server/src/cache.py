from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict
from typing import Any, Optional, Protocol

from src.logging_config import get_logger

logger = get_logger(__name__)


# Interface every cache backend (in-memory or Redis) must implement.
class CacheBackend(Protocol):
    async def get(self, key: str) -> Optional[str]: ...
    async def set(self, key: str, value: str, ttl_seconds: int) -> None: ...
    async def set_if_absent(self, key: str, value: str, ttl_seconds: int) -> bool: ...
    async def incr(self, key: str, amount: int, ttl_seconds: int) -> int: ...
    async def delete(self, key: str) -> None: ...


# A simple TTL + LRU cache for single-process deployments. TTL expires lazily
# on access (no background sweep, dependency-free); max_entries enforces a
# hard ceiling via LRU eviction so an unbounded query-text keyspace can't leak
# memory forever. Not shared across processes/replicas — use RedisCache for that.
class InMemoryTTLCache:
    def __init__(self, max_entries: int = 5000):
        self._store: "OrderedDict[str, tuple[float, str]]" = OrderedDict()
        self._max_entries = max_entries

    # Return the cached value if present and unexpired, else None; refreshes LRU order on hit.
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

    # Store a value with a TTL, evicting the least-recently-used entry if at capacity.
    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        if key in self._store:
            del self._store[key]
        elif len(self._store) >= self._max_entries:
            self._store.popitem(last=False)  # evict least-recently-used
        self._store[key] = (time.monotonic() + ttl_seconds, value)

    # Atomically store a value only when the key does not already exist.
    async def set_if_absent(self, key: str, value: str, ttl_seconds: int) -> bool:
        entry = self._store.get(key)
        if entry is not None:
            expires_at, _ = entry
            if expires_at < time.monotonic():
                del self._store[key]
            else:
                self._store.move_to_end(key)
                return False
        if len(self._store) >= self._max_entries:
            self._store.popitem(last=False)
        self._store[key] = (time.monotonic() + ttl_seconds, value)
        return True

    # Add `amount` to an integer counter and return the new value. The TTL is
    # set only when the counter is created (like Redis INCRBY + EXPIRE NX).
    # Atomic w.r.t. other coroutines: there is no await between read and write.
    async def incr(self, key: str, amount: int, ttl_seconds: int) -> int:
        now = time.monotonic()
        entry = self._store.get(key)
        if entry is None or entry[0] < now:
            expires_at, value = now + ttl_seconds, 0
            if entry is None and len(self._store) >= self._max_entries:
                self._store.popitem(last=False)
        else:
            expires_at, value = entry[0], int(entry[1])
        value += amount
        self._store[key] = (expires_at, str(value))
        self._store.move_to_end(key)
        return value

    # Remove a key if present (no-op if missing).
    async def delete(self, key: str) -> None:
        self._store.pop(key, None)


# Redis-backed cache for multi-instance production deployments. Uses native
# Redis TTLs (SETEX) instead of reimplementing expiry, so entries are cleaned
# up by Redis itself even if this process never reads them again.
class RedisCache:
    def __init__(self, redis_url: str):
        try:
            from redis.asyncio import Redis  # local import: optional dependency
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise RuntimeError(
                "REDIS_URL is configured but the 'redis' package is not installed. "
                "Install it with `pip install redis` to use RedisCache."
            ) from exc
        self._client = Redis.from_url(redis_url, decode_responses=True, max_connections=20)

    # Fetch a key from Redis; degrades to a cache miss (returns None) on any backend error.
    async def get(self, key: str) -> Optional[str]:
        try:
            value = await self._client.get(key)
            # decode_responses=True on the client means this is always str|None
            # at runtime, but the redis-py stubs still type .get() as
            # bytes|str|None, so narrow explicitly here for both the type
            # checker and defense-in-depth if that flag is ever changed.
            if isinstance(value, bytes):
                return value.decode("utf-8")
            return value if isinstance(value, (str, type(None))) else bytes(value).decode("utf-8")
        except Exception:
            # A cache backend hiccup should degrade to "cache miss", not
            # take down the whole request.
            logger.warning("Redis GET failed for key=%s; treating as cache miss", key, exc_info=True)
            return None

    # Write a key to Redis with a TTL; logs and swallows any backend error instead of raising.
    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        try:
            await self._client.set(key, value, ex=ttl_seconds)
        except Exception:
            logger.warning("Redis SET failed for key=%s; continuing without caching", key, exc_info=True)

    # Atomically store a value only when the key does not already exist.
    async def set_if_absent(self, key: str, value: str, ttl_seconds: int) -> bool:
        try:
            return bool(await self._client.set(key, value, ex=ttl_seconds, nx=True))
        except Exception:
            # Fail open: returning False here would make the global RAG
            # cooldown think the lock is always held, blocking RAG forever.
            logger.warning("Redis SET NX failed for key=%s; failing open", key, exc_info=True)
            return True

    # Atomic INCRBY; EXPIRE NX in the same MULTI so the TTL is set exactly once.
    # Raises on backend errors: callers decide whether to fail open.
    async def incr(self, key: str, amount: int, ttl_seconds: int) -> int:
        async with self._client.pipeline(transaction=True) as pipe:
            pipe.incrby(key, amount)
            pipe.expire(key, ttl_seconds, nx=True)
            value, _ = await pipe.execute()
        return int(value)

    # Delete a key from Redis; logs and swallows any backend error instead of raising.
    async def delete(self, key: str) -> None:
        try:
            await self._client.delete(key)
        except Exception:
            logger.warning("Redis DELETE failed for key=%s", key, exc_info=True)


# Pick the right CacheBackend based on config: Redis if REDIS_URL is set, otherwise in-memory.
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


# Build a fixed-length, collision-resistant cache key by hashing normalized (namespace + parts).
def make_cache_key(namespace: str, *parts: str) -> str:
    normalized = "\x1f".join(p.strip().lower() for p in parts)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return f"{namespace}:{digest}"


# Thin convenience wrapper around a CacheBackend for JSON-serializable payloads,
# so call sites don't repeat json.dumps/json.loads + try/except.
class JSONCache:
    def __init__(self, backend: CacheBackend):
        self._backend = backend

    # Fetch and JSON-decode a value; returns None on miss or on corrupt/undecodable data.
    async def get(self, key: str) -> Optional[Any]:
        raw = await self._backend.get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            logger.warning("Corrupt cache entry for key=%s; ignoring", key)
            return None

    # JSON-encode a value and store it with a TTL.
    async def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        await self._backend.set(key, json.dumps(value), ttl_seconds)

    # Delete a key.
    async def delete(self, key: str) -> None:
        await self._backend.delete(key)

# Caching layer.
#
# Two things get cached, for two different reasons:
#
# 1. Final recommendation payloads, keyed by (normalized query, target_genre,
#    emotion override) -> the full RecommendationResponse JSON.
#    Reason: cost. Every miss costs 1 emotion-detection call, 1 query-synthesis
#    call, 1 embedding call, N reason-generation calls, and N TMDB calls.
#    TTL is relatively short (default 1h) because "top matches for a mood" is
#    allowed to shift as the corpus / trending catalog changes.
#
# 2. Query embedding vectors (and emotion-detection results), keyed by the
#    cleaned query text alone. Reason: many different users type semantically
#    identical or literally identical short queries ("sad movie", "something
#    funny"). Embeddings are deterministic for a given input, so it's safe to
#    reuse them across users/requests even when the final result cache misses
#    (e.g. because target_genre differs). TTL is longer (default 24h).
#
# Backend choice:
#   * Single instance / local dev -> in-memory (`InMemoryTTLCache`). Zero
#     infra, but state is lost on restart and not shared across replicas.
#   * Multiple replicas / real production -> Redis (`RedisCache`). Shared,
#     survives restarts, has real TTL support.
#
# `get_cache_backend()` picks the right one based on settings, so the rest of
# the app only ever talks to the `CacheBackend` interface.
