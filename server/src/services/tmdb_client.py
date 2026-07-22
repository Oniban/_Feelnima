import asyncio
import random

import httpx

from src.cache import JSONCache, make_cache_key
from src.config import Settings
from src.exceptions import UpstreamServiceError
from src.logging_config import get_logger
from src.services.tmdb_auth import tmdb_auth_for_request

logger = get_logger(__name__)

# TMDB's CDN caps out at roughly 40-50 req/s and ~20 concurrent connections
# PER SOURCE IP (see developer.themoviedb.org/docs/rate-limiting). Since our
# whole backend shares one outbound IP, this must be a shared, process-wide
# limit across every concurrent user request — not a per-request limit —
# or a burst of simultaneous users can trip TMDB's 429s for everyone.
_RETRYABLE_STATUS_CODES = {408, 425, 429, 500, 502, 503, 504}


class TMDBNotConfiguredError(RuntimeError):
    """Raised when TMDB_API_READ_ACCESS_TOKEN is missing from settings.

    There is deliberately no sample-data fallback: a misconfigured deployment
    should fail loudly at startup (same pattern as LLMService and VectorDB
    below) rather than silently serving fake movies to real users.
    """


class TMDBClient:
    """Async TMDB v3 movie detail fetcher with shared concurrency limit and cache."""

    def __init__(self, settings: Settings, cache: JSONCache | None = None):
        if not settings.tmdb_credential:
            raise TMDBNotConfiguredError(
                "TMDB credentials are required. Set TMDB_API_READ_ACCESS_TOKEN (v4 JWT) "
                "or TMDB_API_KEY (v3) in your environment/.env."
            )
        self.settings = settings
        self.cache = cache
        self.base_url = "https://api.tmdb.org/3"
        self._client = httpx.AsyncClient(timeout=12.0)
        self._semaphore = asyncio.Semaphore(settings.tmdb_max_concurrency)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch_movie(self, tmdb_id: int) -> dict | None:
        """Fetch full movie metadata from TMDB, with JSON cache keyed by tmdb_id."""
        # Bind to a local variable once: narrowing `self.cache is not None`
        # doesn't reliably persist across `await` points or separate `if`
        # blocks the way narrowing a local variable does, which is exactly
        # what was tripping the type checker (self.cache.get/set flagged as
        # possibly None even though cache_key could only be set when it
        # wasn't). Narrowing `cache` here fixes that at the source instead of
        # silencing it with a cast or `# type: ignore`.
        cache = self.cache
        cache_key = make_cache_key("tmdb_movie", str(tmdb_id)) if cache is not None else None

        if cache is not None and cache_key is not None:
            cached = await cache.get(cache_key)
            if cached is not None:
                return cached

        async with self._semaphore:
            data = await self._get_with_retry(
                f"{self.base_url}/movie/{tmdb_id}",
                params={"append_to_response": "external_ids"},
            )

        if data is not None and cache is not None and cache_key is not None:
            # Movie metadata changes rarely; a long TTL keeps repeat lookups
            # (the same popular movie surfacing for many different users)
            # from re-hitting TMDB at all.
            await cache.set(cache_key, data, self.settings.tmdb_movie_cache_ttl_seconds)
        return data

    async def _get_with_retry(self, url: str, params: dict | None = None, max_retries: int = 2) -> dict | None:
        delay = 0.4
        for attempt in range(max_retries + 1):
            try:
                auth_headers, auth_params = tmdb_auth_for_request(self.settings.tmdb_credential)
                query_params = {**auth_params, **(params or {})}
                response = await self._client.get(url, headers=auth_headers, params=query_params)
            except httpx.TransportError as exc:
                logger.warning("TMDB transport error (attempt %d/%d) for %s: %s", attempt + 1, max_retries + 1, url, exc)
            else:
                if response.status_code == 404:
                    return None  # movie genuinely doesn't exist; not an error
                if response.status_code < 400:
                    return response.json()
                if response.status_code not in _RETRYABLE_STATUS_CODES:
                    logger.error("TMDB request failed with status %d for %s", response.status_code, url)
                    raise UpstreamServiceError(
                        "We couldn't load movie details right now.",
                        log_message=f"TMDB {response.status_code} on {url}: {response.text[:300]}",
                    )
                retry_after = response.headers.get("retry-after")
                if retry_after:
                    try:
                        delay = max(delay, float(retry_after))
                    except ValueError:
                        pass
                logger.warning(
                    "TMDB request failed with retryable status %d (attempt %d/%d) for %s",
                    response.status_code, attempt + 1, max_retries + 1, url,
                )

            if attempt < max_retries:
                await asyncio.sleep(delay + random.uniform(0, delay * 0.5))
                delay *= 2

        raise UpstreamServiceError(
            "We couldn't load movie details right now.",
            log_message=f"TMDB request to {url} failed after {max_retries + 1} attempts",
        )

    @staticmethod
    def normalize_movie(raw: dict) -> dict:
        """Map a TMDB movie JSON object into the API's MovieRecommendation fields."""
        external_ids = raw.get("external_ids") if isinstance(raw.get("external_ids"), dict) else {}
        imdb_id = external_ids.get("imdb_id") if external_ids else None
        return {
            "tmdb_id": int(raw.get("id", 0)),
            "title": raw.get("title") or raw.get("name") or "Untitled",
            "overview": raw.get("overview") or "",
            "genres": [genre.get("name", "") for genre in raw.get("genres", []) if isinstance(genre, dict) and genre.get("name")],
            "poster_path": raw.get("poster_path"),
            "tagline": raw.get("tagline") or "",
            "vote_average": raw.get("vote_average"),
            "release_date": raw.get("release_date") or "",
            "imdb_id": imdb_id,
        }
