import asyncio
import gzip
import json
import os
from datetime import datetime, timezone
from urllib.request import urlopen

import httpx
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qmodels

from src.config import get_settings
from src.services.llm_service import LLMService


def daily_export_url() -> str:
    now = datetime.now(timezone.utc)
    return f"http://files.tmdb.org/p/exports/movie_ids_{now:%m_%d_%Y}.json.gz"


def fetch_candidate_ids(min_popularity: float = 15.0, max_ids: int | None = None) -> list[int]:
    ids: list[int] = []
    with urlopen(daily_export_url(), timeout=60) as response:
        with gzip.GzipFile(fileobj=response) as gz:
            for raw_line in gz:
                item = json.loads(raw_line)
                if item.get("popularity", 0.0) >= min_popularity and not item.get("adult", True):
                    ids.append(int(item["id"]))
                    if max_ids and len(ids) >= max_ids:
                        break
    return ids


async def fetch_movie(client: httpx.AsyncClient, limiter: asyncio.Semaphore, movie_id: int, token: str) -> dict | None:
    async with limiter:
        response = await client.get(
            f"https://api.themoviedb.org/3/movie/{movie_id}?append_to_response=keywords",
            headers={"Authorization": f"Bearer {token}"},
        )
        if response.status_code >= 400:
            return None
        data = response.json()
        keywords = data.get("keywords", {}).get("keywords", [])
        return {
            "id": data.get("id"),
            "title": data.get("title", ""),
            "overview": data.get("overview", ""),
            "genres": [genre.get("name") for genre in data.get("genres", []) if genre.get("name")],
            "release_date": data.get("release_date", ""),
            "keywords": [keyword.get("name") for keyword in keywords if keyword.get("name")],
        }


def semantic_document(movie: dict) -> str:
    return "\n".join(
        [
            f"Title: {movie.get('title', '')}",
            f"Release Date: {movie.get('release_date', '')}",
            f"Genres: {', '.join(movie.get('genres', []))}",
            f"Keywords: {', '.join(movie.get('keywords', []))}",
            f"Overview: {movie.get('overview', '')}",
        ]
    )


async def main() -> None:
    settings = get_settings()
    if not settings.tmdb_api_read_access_token:
        raise RuntimeError("TMDB_API_READ_ACCESS_TOKEN is required for ingestion")
    if not settings.qdrant_host or not settings.qdrant_api_key:
        raise RuntimeError("QDRANT_HOST and QDRANT_API_KEY are required for ingestion")

    max_ids = int(os.getenv("INGEST_MAX_IDS", "0")) or None
    candidate_ids = fetch_candidate_ids(max_ids=max_ids)
    limiter = asyncio.Semaphore(30)
    async with httpx.AsyncClient(timeout=20.0) as client:
        movies = await asyncio.gather(
            *(fetch_movie(client, limiter, movie_id, settings.tmdb_api_read_access_token) for movie_id in candidate_ids)
        )
    movies = [movie for movie in movies if movie and movie.get("overview")]

    llm = LLMService(settings)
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

    for offset in range(0, len(movies), 100):
        batch = movies[offset : offset + 100]
        vectors = await llm.embed_texts([semantic_document(movie) for movie in batch])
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
        print(f"Upserted {offset + len(batch)} / {len(movies)} movies")


if __name__ == "__main__":
    asyncio.run(main())
