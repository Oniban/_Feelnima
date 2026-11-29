import asyncio
from typing import Literal

from qdrant_client import AsyncQdrantClient
from qdrant_client.common.client_exceptions import ResourceExhaustedResponse
from qdrant_client.http import models as qmodels
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from src.config import Settings
from src.exceptions import VectorDBUnavailableError
from src.logging_config import get_logger

logger = get_logger(__name__)

_RETRYABLE_SERVER_STATUS = {429, 500, 502, 503, 504}

# Named vectors in the collection (created by scripts/ingest_tmdb.py).
DENSE_VECTOR = "dense"
SPARSE_VECTOR = "bm25"
SearchMode = Literal["hybrid", "dense", "sparse"]


class VectorDBNotConfiguredError(RuntimeError):
    """Raised when Qdrant host/API key are missing from settings."""


class VectorDB:
    """Thin async wrapper around Qdrant for cosine search with optional genre filter."""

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
        self.client = AsyncQdrantClient(
            url=settings.qdrant_host,
            api_key=settings.qdrant_api_key,
            check_compatibility=False,
        )

    async def aclose(self) -> None:
        await self.client.close()

    async def search(
        self,
        query: tuple[list[float], qmodels.SparseVector],
        target_genre: str | None = None,
        limit: int = 10,
        mode: SearchMode = "hybrid",
    ) -> list[dict]:
        """Search the collection. ``hybrid`` fuses dense (semantic) and BM25
        (keyword) rankings with Reciprocal Rank Fusion; ``dense``/``sparse``
        run one side alone (used by scripts/evaluate.py for ablations)."""
        dense, sparse = query
        query_filter = None
        if target_genre:
            # Payload stores TMDB genre names (e.g. "Mystery"); title-case user input.
            query_filter = qmodels.Filter(
                must=[qmodels.FieldCondition(key="genres", match=qmodels.MatchAny(any=[target_genre.strip().title()]))]
            )
        kwargs: dict
        if mode == "hybrid":
            # Each side over-fetches so RRF has enough overlap to work with.
            kwargs = {
                "prefetch": [
                    qmodels.Prefetch(query=dense, using=DENSE_VECTOR, filter=query_filter, limit=limit * 2),
                    qmodels.Prefetch(query=sparse, using=SPARSE_VECTOR, filter=query_filter, limit=limit * 2),
                ],
                "query": qmodels.FusionQuery(fusion=qmodels.Fusion.RRF),
            }
        else:
            kwargs = {
                "query": dense if mode == "dense" else sparse,
                "using": DENSE_VECTOR if mode == "dense" else SPARSE_VECTOR,
                "query_filter": query_filter,
            }
        results = await self._with_retry(
            lambda: self.client.query_points(collection_name=self.settings.qdrant_collection, limit=limit, **kwargs)
        )
        return [{"payload": hit.payload or {}, "score": hit.score} for hit in results.points]

    # Rate Limiting the db search
    @staticmethod
    async def _with_retry(operation, max_retries: int = 2, base_delay: float = 0.3):
        last_error: BaseException | None = None
        for attempt in range(max_retries + 1):
            try:
                return await operation()
            except ResourceExhaustedResponse as exc:
                last_error = exc
                if attempt < max_retries:
                    wait_s = getattr(exc, "retry_after_s", None) or base_delay * (2 ** attempt)
                    logger.warning(
                        "Qdrant rate-limited us (attempt %d/%d); waiting %.1fs as requested",
                        attempt + 1, max_retries + 1, wait_s,
                    )
                    await asyncio.sleep(wait_s)
                continue
            except UnexpectedResponse as exc:
                status_code = getattr(exc, "status_code", None)
                if status_code not in _RETRYABLE_SERVER_STATUS:
                    logger.error("Qdrant rejected the request (status=%s): %s", status_code, exc)
                    raise VectorDBUnavailableError(
                        log_message=f"Qdrant returned non-retryable status {status_code}: {exc}"
                    ) from exc
                last_error = exc
            except ResponseHandlingException as exc:
                # Network-level failure talking to Qdrant (timeout, connection reset, DNS, etc.)
                last_error = exc
            except Exception as exc:  # noqa: BLE001 - last line of defense, must not crash the request
                last_error = exc

            if attempt < max_retries:
                logger.warning(
                    "Qdrant operation failed (attempt %d/%d): %s", attempt + 1, max_retries + 1, last_error
                )
                await asyncio.sleep(base_delay * (2 ** attempt))

        raise VectorDBUnavailableError(
            log_message=f"Qdrant operation failed after {max_retries + 1} attempts: {last_error}"
        )
