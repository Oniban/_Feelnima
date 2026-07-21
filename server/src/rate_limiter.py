from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Request

from src.cache import CacheBackend, JSONCache
from src.exceptions import RateLimitExceededError
from src.logging_config import get_logger

logger = get_logger(__name__)


# Config for all three limits, sourced from Settings and passed into RateLimiter.
@dataclass
class RateLimitSettings:
    concurrency_limit: int = 10
    velocity_max_requests: int = 5
    velocity_window_seconds: int = 10
    daily_quota: int = 50
    trust_proxy_headers: bool = False


# Best-effort client identity for rate limiting. X-Forwarded-For is only trusted
# when trust_proxy_headers is explicitly enabled, since otherwise any client
# could spoof it and dodge rate limits entirely; falls back to the raw connection host.
def client_identifier(request: Request, trust_proxy_headers: bool) -> str:
    if trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


# Token-bucket-style velocity limiter backed by a CacheBackend. State per client
# is a small JSON blob ({"tokens": float, "updated_at": float}); each check
# refills based on elapsed time then attempts to consume one token. Fixed
# capacity == max_requests, refilling at max_requests/window_seconds tokens/sec,
# allowing short bursts up to bucket size while enforcing the average rate.
class VelocityLimiter:
    def __init__(self, cache: CacheBackend, max_requests: int, window_seconds: int):
        self._cache = JSONCache(cache)
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._refill_rate = max_requests / window_seconds if window_seconds > 0 else max_requests

    # Refill this client's token bucket based on elapsed time, consume one token,
    # and raise RateLimitExceededError if none remain.
    async def check(self, client_id: str) -> None:
        key = f"ratelimit:velocity:{client_id}"
        now = time.time()
        state = await self._cache.get(key)
        if state is None:
            tokens = float(self._max_requests) - 1
        else:
            elapsed = max(0.0, now - state.get("updated_at", now))
            tokens = min(self._max_requests, state.get("tokens", 0.0) + elapsed * self._refill_rate) - 1

        if tokens < 0:
            retry_after = abs(tokens) / self._refill_rate if self._refill_rate > 0 else self._window_seconds
            raise RateLimitExceededError(
                f"Too many requests. Please wait {round(retry_after)}s before trying again.",
                retry_after=retry_after,
                log_message=f"velocity limit hit for client={client_id}",
            )

        await self._cache.set(key, {"tokens": tokens, "updated_at": now}, ttl_seconds=self._window_seconds * 2)


# Fixed daily request count per client, reset at UTC midnight. Keys are namespaced
# by the current UTC date so no explicit reset job is needed — yesterday's key
# simply stops being read and expires via its own TTL.
class DailyQuota:
    def __init__(self, cache: CacheBackend, daily_limit: int):
        self._cache = cache
        self._daily_limit = daily_limit

    # Build today's cache key for this client (namespaced by UTC date).
    @staticmethod
    def _today_key(client_id: str) -> str:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return f"ratelimit:daily:{today}:{client_id}"

    # Seconds remaining until UTC midnight, used as the TTL for today's counter.
    @staticmethod
    def _seconds_until_midnight_utc() -> int:
        now = datetime.now(timezone.utc)
        tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return max(1, int((tomorrow - now).total_seconds()))

    # Check today's request count against the daily limit and increment it;
    # raises RateLimitExceededError if the client is already at/over quota.
    async def check_and_increment(self, client_id: str) -> None:
        key = self._today_key(client_id)
        raw = await self._cache.get(key)
        count = int(raw) if raw is not None else 0
        if count >= self._daily_limit:
            raise RateLimitExceededError(
                "You've reached today's request limit. Please try again tomorrow.",
                retry_after=self._seconds_until_midnight_utc(),
                log_message=f"daily quota exceeded for client={client_id} ({count}/{self._daily_limit})",
            )
        await self._cache.set(key, str(count + 1), ttl_seconds=self._seconds_until_midnight_utc() + 60)


# Simple process-local, non-blocking concurrency counter. Deliberately NOT built
# on asyncio.Semaphore (no public non-blocking try-acquire, and reaching into
# its private _value would tie this to a CPython implementation detail). A plain
# int counter is correct here because asyncio is single-threaded/cooperative, so
# a synchronous method with no `await` is already atomic w.r.t. other coroutines.
# Raises immediately (does not queue) when at capacity, so callers get a fast,
# honest 429 instead of an unbounded wait behind a growing backlog.
class ConcurrencyLimiter:
    def __init__(self, limit: int):
        self._limit = limit
        self._in_use = 0

    # Try to take a concurrency slot; returns False immediately if already at capacity.
    def acquire_nowait(self) -> bool:
        if self._in_use >= self._limit:
            return False
        self._in_use += 1
        return True

    # Release a previously acquired concurrency slot (never goes below zero).
    def release(self) -> None:
        self._in_use = max(0, self._in_use - 1)


# Handle returned to the route handler so it can release its slot in a `finally`
# block, guaranteeing release even if the handler raises.
@dataclass
class ConcurrencySlot:
    _limiter: ConcurrencyLimiter

    # Release this slot back to the ConcurrencyLimiter.
    def release(self) -> None:
        self._limiter.release()


# Facade combining all three limits. Use as a FastAPI dependency:
#   slot = await rate_limiter.enforce(request)
#   try: ...
#   finally: slot.release()
class RateLimiter:
    def __init__(self, cache: CacheBackend, settings: RateLimitSettings):
        self._settings = settings
        self._concurrency = ConcurrencyLimiter(settings.concurrency_limit)
        self._velocity = VelocityLimiter(cache, settings.velocity_max_requests, settings.velocity_window_seconds)
        self._daily = DailyQuota(cache, settings.daily_quota)

    # Enforce concurrency, velocity, and daily-quota limits for this request's
    # client, in that order; returns a ConcurrencySlot the caller must release.
    # Velocity/quota backend errors fail OPEN (log + let the request through)
    # so an infra hiccup doesn't block legitimate traffic.
    async def enforce(self, request: Request) -> ConcurrencySlot:
        client_id = client_identifier(request, self._settings.trust_proxy_headers)

        if not self._concurrency.acquire_nowait():
            raise RateLimitExceededError(
                "We're at capacity right now. Please try again in a moment.",
                retry_after=2,
                log_message="global concurrency limit reached",
            )

        try:
            await self._velocity.check(client_id)
            await self._daily.check_and_increment(client_id)
        except RateLimitExceededError:
            self._concurrency.release()
            raise
        except Exception:
            # A cache backend hiccup while checking velocity/quota should not
            # block legitimate traffic, so we fail OPEN on infra errors here
            # (log loudly, let the request through). The concurrency slot
            # itself is unaffected and still needs to be released by the caller.
            logger.warning("Rate limit check failed open due to backend error", exc_info=True)

        return ConcurrencySlot(self._concurrency)


# 1. Concurrency limit (process-local semaphore)
#    Protects THIS instance's connection pools to Gemini/TMDB/Qdrant from being
#    overwhelmed if, say, 200 requests land in the same second. This is
#    deliberately per-process/in-memory even in a multi-replica deployment:
#    each replica has its own outbound connection pool, so each replica should
#    cap its own concurrency independently. There is nothing to coordinate
#    across replicas here.
#
# 2. Per-client velocity limit (token bucket, "N requests per M seconds")
#    Stops a single user/IP from rapid-firing requests. This DOES need to be
#    shared across replicas in production (a client hitting different replicas
#    round-robin shouldn't get a free multiplier on their limit), which is why
#    the token bucket state lives behind the same `CacheBackend` abstraction
#    used for response caching (Redis in production, in-memory for local dev).
#
# 3. Daily quota (fixed count per client per UTC day)
#    Caps API cost exposure per user. Same sharing consideration as #2.
#
# Token bucket refill is computed lazily from elapsed wall-clock time rather
# than a background timer thread, so it works identically whether the backend
# is in-memory or Redis.
