"""Qdrant ingestion job (pipeline stage 1).
    python -m ingest_tmdb
    python -m ingest_tmdb --min-popularity 5 --max-ids 2000
    python -m ingest_tmdb --dry-run   # fetch + embed but skip the Qdrant upsert
"""
import argparse
import asyncio
import gzip
import json
import random
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import httpx
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qmodels

from src.config import get_settings
from src.logging_config import get_logger, setup_logging
from src.services.llm_service import LLMService

logger = get_logger("ingest_tmdb")

_EXPORT_URL_TEMPLATE = "http://files.tmdb.org/p/exports/movie_ids_{date:%m_%d_%Y}.json.gz"
_MAX_CANDIDATE_DATE_ATTEMPTS = 2

def _export_url_for(date: datetime) -> str:
    return _EXPORT_URL_TEMPLATE.format(date=date)

def _download_and_filter(url: str, min_popularity: float, max_ids: int | None) -> list[int]:
    # This function doesnt block the event loop, it uses stream-decompress called via asyncio.to_thread in fetch_candidate_ids
    ids: list[int] = []
    with urllib.request.urlopen(url, timeout=60) as response:
        with gzip.GzipFile(fileobj=response) as gz:
            for raw_line in gz:
                if not raw_line.strip():
                    continue
                item = json.loads(raw_line)
                if item.get("popularity", 0.0) >= min_popularity:
                    ids.append(int(item["id"]))
                    if max_ids and len(ids) >= max_ids:
                        break
    return ids

async def fetch_candidate_ids(min_popularity: float, max_ids: int | None = None) -> list[int]:
    now = datetime.now(timezone.utc)
    last_error: Exception | None = None
    # If todays tmdb data isnt available, we search for yesterdays
    for days_back in range(_MAX_CANDIDATE_DATE_ATTEMPTS):
        candidate_date = now - timedelta(days=days_back)
        url = _export_url_for(candidate_date)
        try:
            ids = await asyncio.to_thread(_download_and_filter, url, min_popularity, max_ids)
            if days_back > 0:
                logger.warning(
                    "Today's TMDB export was not available yet; used %s's export instead",
                    candidate_date.strftime("%Y-%m-%d"),
                )
            logger.info("Fetched %d candidate ids from %s", len(ids), url)
            return ids
        except urllib.error.HTTPError as exc:
            last_error = exc
            logger.warning("TMDB export not available at %s (%s); trying previous day", url, exc.code)
        except urllib.error.URLError as exc:
            last_error = exc
            logger.warning("Network error fetching %s: %s", url, exc)

    raise RuntimeError(f"Could not fetch a TMDB daily export after {_MAX_CANDIDATE_DATE_ATTEMPTS} attempts") from last_error


_RETRYABLE_STATUS_CODES = {408, 425, 429, 500, 502, 503, 504}


async def fetch_movie(
    client: httpx.AsyncClient,
    limiter: asyncio.Semaphore,
    movie_id: int,
    token: str,
    max_retries: int = 2,
) -> dict | None:
    # If any metadata about the movie is missing we simply replace it with None instead of raising an error and stopping the whole process
    delay = 0.4
    async with limiter:
        for attempt in range(max_retries + 1):
            try:
                response = await client.get(
                    f"https://api.tmdb.org/3/movie/{movie_id}",
                    params={"api_key": token, "append_to_response": "keywords"},
                )
            except httpx.TransportError as exc:
                logger.warning("Transport error fetching movie_id=%d (attempt %d): %s", movie_id, attempt + 1, exc)
            else:
                if response.status_code == 404:
                    return None
                if response.status_code < 400:
                    data = response.json()
                    return {
                        "id": data.get("id"),
                        "title": data.get("title", ""),
                        "overview": data.get("overview", ""),
                        "genres": [genre.get("name") for genre in data.get("genres", []) if genre.get("name")],
                        "release_date": data.get("release_date", ""),
                    }
                if response.status_code not in _RETRYABLE_STATUS_CODES:
                    logger.error("Non-retryable status %d for movie_id=%d", response.status_code, movie_id)
                    return None
                retry_after = response.headers.get("retry-after")
                # Rate limit so that api doensnt get blocked
                if retry_after:
                    try:
                        delay = max(delay, float(retry_after))
                    except ValueError:
                        pass

            if attempt < max_retries:
                await asyncio.sleep(delay + random.uniform(0, delay * 0.5))
                delay *= 2

    logger.warning("Giving up on movie_id=%d after %d attempts", movie_id, max_retries + 1)
    return None


# Clumps all the data regarding a movie for better semantic search
def semantic_document(movie: dict) -> str:
    return "\n".join(
        [
            f"Title: {movie.get('title', '')}",
            f"Release Date: {movie.get('release_date', '')}",
            f"Genres: {', '.join(movie.get('genres', []))}",
            f"Overview: {movie.get('overview', '')}",
        ]
    )


def parse_args() -> argparse.Namespace:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-popularity", type=float, default=settings.tmdb_min_popularity)
    parser.add_argument("--max-ids", type=int, default=settings.tmdb_max_ids)
    parser.add_argument(
        "--dry-run", action="store_true", help="Fetch and embed movies but skip writing to Qdrant"
    )
    return parser.parse_args()


async def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    args = parse_args()

    if not settings.tmdb_api_read_access_token:
        raise RuntimeError("TMDB_API_READ_ACCESS_TOKEN is required for ingestion")
    if not args.dry_run and (not settings.qdrant_host or not settings.qdrant_api_key):
        raise RuntimeError("QDRANT_HOST and QDRANT_API_KEY are required for ingestion (or pass --dry-run)")

    candidate_ids = await fetch_candidate_ids(args.min_popularity, args.max_ids)
    logger.info("Ingesting up to %d candidate movies (min_popularity=%.1f)", len(candidate_ids), args.min_popularity)
    # Fetching all the movies in a batch using asyncio.gather
    limiter = asyncio.Semaphore(settings.tmdb_max_concurrency)
    async with httpx.AsyncClient(timeout=20.0) as client:
        movies = await asyncio.gather(
            *(
                fetch_movie(client, limiter, movie_id, settings.tmdb_api_read_access_token)
                for movie_id in candidate_ids
            ),
            return_exceptions=True,
        )

    clean_movies = []
    for movie_id, movie in zip(candidate_ids, movies):
        if isinstance(movie, BaseException):
            logger.warning("Unexpected error fetching movie_id=%s: %s", movie_id, movie)
            continue
        if movie and movie.get("overview"):
            clean_movies.append(movie)
    logger.info("%d/%d candidates have usable overviews and will be embedded", len(clean_movies), len(candidate_ids))

    llm = LLMService(settings)
    qdrant = None
    try:
        if not args.dry_run:
            qdrant = AsyncQdrantClient(url=settings.qdrant_host, api_key=settings.qdrant_api_key)
            collections = await qdrant.get_collections()
            if settings.qdrant_collection not in {item.name for item in collections.collections}:
                await qdrant.create_collection(
                    collection_name=settings.qdrant_collection,
                    vectors_config=qmodels.VectorParams(
                        size=settings.embedding_dimensions,
                        distance=qmodels.Distance.COSINE,
                    ),
                )
        # QDrant ingesting all the movies
        failed_batches: list[int] = []
        for offset in range(0, len(clean_movies), 100):
            batch = clean_movies[offset : offset + 100]
            try:
                vectors = await llm.embed_texts([semantic_document(movie) for movie in batch])
                if qdrant is not None:
                    points = [
                        qmodels.PointStruct(
                            id=int(movie["id"]),
                            vector=vector,
                            payload={
                                "tmdb_id": int(movie["id"]),
                                "title": movie["title"],
                                "genres": movie["genres"],
                                "release_date": movie["release_date"],
                            },
                        )
                        for movie, vector in zip(batch, vectors)
                    ]
                    await qdrant.upsert(collection_name=settings.qdrant_collection, points=points)
                logger.info("Upserted %d / %d movies", offset + len(batch), len(clean_movies))
            except Exception:
                logger.exception("Batch at offset %d failed; continuing with remaining batches", offset)
                failed_batches.append(offset)

        if failed_batches:
            logger.warning(
                "%d batch(es) failed and were skipped (offsets: %s); "
                "re-run with the same arguments to retry (upserts are idempotent by tmdb id)",
                len(failed_batches),
                failed_batches,
            )
    finally:
        await llm.aclose()
        if qdrant is not None:
            await qdrant.close()


if __name__ == "__main__":
    asyncio.run(main())
