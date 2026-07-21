# Local embedding generation via FastEmbed (Qdrant's own ONNX-based embedding library)
from __future__ import annotations

import asyncio

from fastembed import TextEmbedding

from src.config import Settings
from src.logging_config import get_logger

logger = get_logger(__name__)

# BAAI/bge models were trained to distinguish short search queries from
# longer indexed passages via these literal prefixes; adding them measurably
# improves retrieval quality over embedding the raw text unprefixed.
_QUERY_PREFIX = "query: "
_PASSAGE_PREFIX = "passage: "


class EmbeddingService:
    """Thin async wrapper around FastEmbed's synchronous, CPU/GPU-bound
    TextEmbedding model.

    The ONNX model loads once per process (~0.2GB for bge-base-en-v1.5,
    downloaded from Hugging Face on first run and cached locally after) and
    is reused for every call — constructing this class per-request would be
    far too slow.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        providers = None
        if settings.embedding_use_gpu:
            # Only takes effect if the `onnxruntime-gpu` package is installed
            # (e.g. via `pip install fastembed-gpu` instead of plain
            # `fastembed`) AND this machine has a working NVIDIA CUDA +
            # cuDNN setup. If you don't have a CUDA-capable GPU, leave
            # EMBEDDING_USE_GPU=false — CPU inference on this model is fast
            # enough on its own for a corpus this size.
            providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]

        logger.info(
            "Loading local embedding model %s (gpu=%s)...",
            settings.local_embedding_model_id,
            settings.embedding_use_gpu,
        )
        self._model = TextEmbedding(
            model_name=settings.local_embedding_model_id,
            providers=providers,
        )
        logger.info("Local embedding model ready")

    async def embed_query(self, text: str) -> list[float]:
        """Embed a single search query (live /api/recommend path)."""
        vectors = await asyncio.to_thread(self._embed_sync, [_QUERY_PREFIX + text])
        return vectors[0]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of documents (ingestion path)."""
        prefixed = [_PASSAGE_PREFIX + text for text in texts]
        return await asyncio.to_thread(self._embed_sync, prefixed)

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        # fastembed's .embed() returns a generator of numpy arrays; this runs
        # inside a worker thread (via asyncio.to_thread above) since it's a
        # CPU-bound blocking call and would otherwise stall the event loop —
        # a real concern here since embed_query() runs on every live request.
        return [vector.tolist() for vector in self._model.embed(texts)]

    async def aclose(self) -> None:
        # No network connections or file handles to release — the ONNX
        # runtime session is cleaned up on garbage collection. This method
        # exists only so main.py's lifespan cleanup loop can treat this
        # service the same way as LLMService/VectorDB/TMDBClient.
        pass
