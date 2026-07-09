try:
    from qdrant_client import AsyncQdrantClient
    from qdrant_client.http import models as qmodels
except ImportError:  # Keeps local fallback mode usable before optional cloud deps are installed.
    AsyncQdrantClient = None
    qmodels = None

from src.config import Settings
from src.services.tmdb_client import SAMPLE_MOVIES


class VectorDB:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = (
            AsyncQdrantClient(url=settings.qdrant_host, api_key=settings.qdrant_api_key)
            if settings.qdrant_host and settings.qdrant_api_key and AsyncQdrantClient
            else None
        )

    async def search(
        self,
        query_vector: list[float],
        target_genre: str | None = None,
        limit: int = 10,
    ) -> list[dict]:
        if not self.client:
            genre = target_genre.lower() if target_genre else None
            movies = [
                movie
                for movie in SAMPLE_MOVIES.values()
                if not genre or any(g["name"].lower() == genre for g in movie.get("genres", []))
            ]
            return [{"payload": {"tmdb_id": movie["id"]}, "score": 1.0} for movie in movies[:limit]]

        query_filter = None
        if target_genre and qmodels:
            query_filter = qmodels.Filter(
                must=[
                    qmodels.FieldCondition(
                        key="genres",
                        match=qmodels.MatchValue(value=target_genre),
                    )
                ]
            )

        results = await self.client.search(
            collection_name=self.settings.qdrant_collection,
            query_vector=query_vector,
            query_filter=query_filter,
            limit=limit,
        )
        return [{"payload": hit.payload or {}, "score": hit.score} for hit in results]

    async def ensure_collection(self, vector_size: int) -> None:
        if not self.client or not qmodels:
            return
        collections = await self.client.get_collections()
        names = {item.name for item in collections.collections}
        if self.settings.qdrant_collection in names:
            return
        await self.client.create_collection(
            collection_name=self.settings.qdrant_collection,
            vectors_config=qmodels.VectorParams(size=vector_size, distance=qmodels.Distance.COSINE),
        )
