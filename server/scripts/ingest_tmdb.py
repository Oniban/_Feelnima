# Qdrant ingestion job (pipeline stage 1).

import argparse
import asyncio
import gzip
import json
import random
import sys
import urllib.error
import urllib.request
from importlib.metadata import PackageNotFoundError, version
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Allow `python scripts/ingest_tmdb.py` from the server/ directory
_SERVER_ROOT = Path(__file__).resolve().parents[1]
if str(_SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(_SERVER_ROOT))

import httpx
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qmodels

from src.config import get_settings
from src.logging_config import get_logger, setup_logging
from src.services.embedding_service import EmbeddingService
from src.services.vector_db import DENSE_VECTOR, SPARSE_VECTOR, VectorDB
from src.services.tmdb_auth import tmdb_auth_for_request, tmdb_credential_hint

logger = get_logger("ingest_tmdb")

_EXPORT_URL_TEMPLATE = "http://files.tmdb.org/p/exports/movie_ids_{date:%m_%d_%Y}.json.gz"
_MAX_CANDIDATE_DATE_ATTEMPTS = 2

def _export_url_for(date: datetime) -> str:
    return _EXPORT_URL_TEMPLATE.format(date=date)

def _download_and_filter(url: str, min_popularity: float, max_ids: int | None) -> list[int]:
    # This function doesnt block the event loop, it uses stream-decompress called via asyncio.to_thread in fetch_candidate_ids
    # The export is ordered by id, not popularity, so collect every match and
    # take the most popular ones; stopping early would just keep the oldest ids.
    matches: list[tuple[float, int]] = []
    with urllib.request.urlopen(url, timeout=60) as response:
        with gzip.GzipFile(fileobj=response) as gz:
            for raw_line in gz:
                if not raw_line.strip():
                    continue
                item = json.loads(raw_line)
                popularity = item.get("popularity", 0.0)
                if popularity >= min_popularity:
                    matches.append((popularity, int(item["id"])))
    matches.sort(reverse=True)
    return [movie_id for _, movie_id in matches[:max_ids or None]]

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
    credential: str,
    max_retries: int = 2,
) -> dict | None:
    # If any metadata about the movie is missing we simply replace it with None instead of raising an error and stopping the whole process
    delay = 0.4
    auth_headers, auth_params = tmdb_auth_for_request(credential)
    async with limiter:
        for attempt in range(max_retries + 1):
            try:
                response = await client.get(
                    f"https://api.tmdb.org/3/movie/{movie_id}",
                    params={**auth_params, "append_to_response": "keywords"},
                    headers=auth_headers,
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
                if response.status_code == 401:
                    logger.error("TMDB authentication failed (401) for movie_id=%d", movie_id)
                    return None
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


def _qdrant_client_package_version() -> str | None:
    try:
        return version("qdrant-client")
    except PackageNotFoundError:
        return None


def _warn_qdrant_client_version() -> None:
    pkg = _qdrant_client_package_version()
    if pkg is None:
        return
    logger.info("Using qdrant-client %s (server should be within one minor version)", pkg)
    parts = pkg.split(".")
    if len(parts) >= 2:
        try:
            minor = int(parts[1])
        except ValueError:
            return
        if minor < 17:
            logger.warning(
                "qdrant-client %s is older than recommended for Qdrant Cloud 1.18.x. "
                "Upgrade in this venv: pip install -r requirements.txt  "
                "(then re-run ingest). Continuing anyway.",
                pkg,
            )


async def embed_documents_with_progress(
    embedder: EmbeddingService,
    movies: list[dict],
    *,
    chunk_size: int = 50,
) -> tuple[list[list[float]], list[qmodels.SparseVector]]:
    documents = [semantic_document(movie) for movie in movies]
    dense: list[list[float]] = []
    sparse: list[qmodels.SparseVector] = []
    total = len(documents)
    for offset in range(0, total, chunk_size):
        chunk = documents[offset : offset + chunk_size]
        end = min(offset + chunk_size, total)
        logger.info("Embedding %d–%d of %d locally (fastembed; not stuck)", offset + 1, end, total)
        chunk_dense, chunk_sparse = await embedder.embed_documents(chunk)
        dense.extend(chunk_dense)
        sparse.extend(chunk_sparse)
    return dense, sparse


def create_qdrant_client(settings):
    """Build AsyncQdrantClient; skip strict version check only when client package is outdated."""
    pkg = _qdrant_client_package_version() or ""
    parts = pkg.split(".")
    check_compatibility = True
    if len(parts) >= 2 and parts[0] == "1":
        try:
            if int(parts[1]) < 17:
                check_compatibility = False
        except ValueError:
            pass
    return AsyncQdrantClient(
        url=settings.qdrant_host,
        api_key=settings.qdrant_api_key,
        check_compatibility=check_compatibility,
        # A 100-point batch (dense + sparse) is ~1.5MB of JSON; the 5s default
        # caused intermittent WriteTimeouts that silently skipped whole batches.
        timeout=60,
    )


def parse_args() -> argparse.Namespace:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Ingest TMDB movies into Qdrant (see scripts/ingest_tmdb.py docstring).")
    parser.add_argument("--min-popularity", type=float, default=settings.tmdb_min_popularity)
    parser.add_argument("--max-ids", type=int, default=settings.tmdb_max_ids)
    parser.add_argument(
        "--dry-run", action="store_true", help="Fetch and embed movies but skip writing to Qdrant"
    )
    return parser.parse_args()


async def verify_tmdb_credential(client: httpx.AsyncClient, credential: str) -> None:
    """Fail fast with a clear message before fetching hundreds of titles."""
    auth_headers, auth_params = tmdb_auth_for_request(credential)
    response = await client.get(
        "https://api.tmdb.org/3/movie/550",
        params=auth_params,
        headers=auth_headers,
    )
    if response.status_code == 401:
        raise RuntimeError(f"TMDB authentication failed (401). {tmdb_credential_hint()}")
    if response.status_code >= 400:
        raise RuntimeError(
            f"TMDB credential check failed with HTTP {response.status_code}. "
            f"Response: {response.text[:200]}"
        )


async def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    args = parse_args()

    credential = settings.tmdb_credential
    if not credential:
        raise RuntimeError(
            "TMDB credentials are required for ingestion. Set TMDB_API_READ_ACCESS_TOKEN "
            "(v4 JWT starting with eyJ) or TMDB_API_KEY (v3 short key) in .env"
        )
    if not args.dry_run and (not settings.qdrant_host or not settings.qdrant_api_key):
        raise RuntimeError("QDRANT_HOST and QDRANT_API_KEY are required for ingestion (or pass --dry-run)")

    candidate_ids = await fetch_candidate_ids(args.min_popularity, args.max_ids)
    logger.info("Ingesting up to %d candidate movies (min_popularity=%.1f)", len(candidate_ids), args.min_popularity)
    # Fetching all the movies in a batch using asyncio.gather
    limiter = asyncio.Semaphore(settings.tmdb_max_concurrency)
    async with httpx.AsyncClient(timeout=20.0) as client:
        await verify_tmdb_credential(client, credential)
        movies = await asyncio.gather(
            *(
                fetch_movie(client, limiter, movie_id, credential)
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

    embedder = EmbeddingService(settings)
    qdrant = None
    try:
        if not args.dry_run:
            _warn_qdrant_client_version()
            qdrant = create_qdrant_client(settings)
            collections = await qdrant.get_collections()
            if settings.qdrant_collection not in {item.name for item in collections.collections}:
                await qdrant.create_collection(
                    collection_name=settings.qdrant_collection,
                    vectors_config={
                        DENSE_VECTOR: qmodels.VectorParams(size=settings.embedding_dimensions, distance=qmodels.Distance.COSINE)
                    },
                    # IDF is computed by Qdrant over the whole collection, which is what makes this BM25.
                    sparse_vectors_config={SPARSE_VECTOR: qmodels.SparseVectorParams(modifier=qmodels.Modifier.IDF)},
                )
            else:
                info = await qdrant.get_collection(settings.qdrant_collection)
                if not isinstance(info.config.params.vectors, dict) or DENSE_VECTOR not in info.config.params.vectors:
                    raise RuntimeError(
                        f"Collection {settings.qdrant_collection!r} uses the old single-vector layout. "
                        "Point QDRANT_COLLECTION at a new name (e.g. movies_hybrid) to ingest the hybrid layout."
                    )
        # QDrant ingesting all the movies
        failed_batches: list[int] = []
        for offset in range(0, len(clean_movies), 100):
            batch = clean_movies[offset : offset + 100]
            try:
                dense, sparse = await embed_documents_with_progress(embedder, batch)
                if qdrant is not None:
                    points = [
                        qmodels.PointStruct(
                            id=int(movie["id"]),
                            vector={DENSE_VECTOR: dense_vector, SPARSE_VECTOR: sparse_vector},
                            payload={
                                "tmdb_id": int(movie["id"]),
                                "title": movie["title"],
                                "overview": movie["overview"],
                                "genres": movie["genres"],
                                "release_date": movie["release_date"],
                            },
                        )
                        for movie, dense_vector, sparse_vector in zip(batch, dense, sparse)
                    ]
                    await VectorDB._with_retry(
                        lambda: qdrant.upsert(collection_name=settings.qdrant_collection, points=points)
                    )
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
        await embedder.aclose()
        if qdrant is not None:
            await qdrant.close()


if __name__ == "__main__":
    asyncio.run(main())
