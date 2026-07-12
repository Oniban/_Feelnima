from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qmodels

from src.config import Settings


class VectorDBNotConfiguredError(RuntimeError):
    """Raised when Qdrant host/API key are missing from settings."""


class VectorDB:
    def __init__(self, settings: Settings):
        if not settings.qdrant_host or not settings.qdrant_api_key:
            missing = [
                name
                for name, value in (
                    ("QDRANT_HOST", settings.qdrant_host),
                    ("QDRANT_API_KEY", settings.qdrant_api_key),
                )
                if not value
            ]
            raise VectorDBNotConfiguredError(
                f"Qdrant is not configured. Missing: {', '.join(missing)}"
            )

        self.settings = settings
        self.client = AsyncQdrantClient(url=settings.qdrant_host, api_key=settings.qdrant_api_key)

    async def search(
        self,
        query_vector: list[float],
        target_genre: str | None = None,
        limit: int = 10,
    ) -> list[dict]:
        query_filter = None
        if target_genre:
            target_genre = target_genre.title()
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
        collections = await self.client.get_collections()
        names = {item.name for item in collections.collections}
        if self.settings.qdrant_collection in names:
            return
        await self.client.create_collection(
            collection_name=self.settings.qdrant_collection,
            vectors_config=qmodels.VectorParams(size=vector_size, distance=qmodels.Distance.COSINE),
        )
