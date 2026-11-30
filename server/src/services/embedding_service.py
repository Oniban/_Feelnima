# Local embedding generation via FastEmbed (Qdrant's own ONNX-based embedding library)
from __future__ import annotations

import asyncio

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client.http import models as qmodels

from src.config import Settings
from src.logging_config import get_logger

logger = get_logger(__name__)

# Prefixes chosen by scripts/tune_retrieval.py on eval/queries.json (nDCG@10):
#   docs "passage: " + query BGE instruction  0.411  <- used
#   docs "passage: " + query "query: "        0.397  (the original setup)
#   docs unprefixed  + query BGE instruction  0.350  (BGE's documented default)
# BGE doesn't document a "passage: " prefix, but it measurably helps here.
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "
PASSAGE_PREFIX = "passage: "
SPARSE_MODEL_ID = "Qdrant/bm25"

Dense = list[float]


class EmbeddingService:
    """Async wrapper around FastEmbed's dense (BGE) and sparse (BM25) models.

    Both ONNX models load once per process and are reused for every call;
    inference runs in a worker thread so it never blocks the event loop.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        # Only takes effect with onnxruntime-gpu (pip install fastembed-gpu) + CUDA.
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if settings.embedding_use_gpu else None

        logger.info("Loading embedding models %s + %s...", settings.local_embedding_model_id, SPARSE_MODEL_ID)
        self._dense = TextEmbedding(model_name=settings.local_embedding_model_id, providers=providers)
        self._sparse = SparseTextEmbedding(model_name=SPARSE_MODEL_ID)
        logger.info("Embedding models ready")

    async def embed_query(self, text: str) -> tuple[Dense, qmodels.SparseVector]:
        """Dense + sparse vectors for one live search query."""
        return await asyncio.to_thread(self._embed_query_sync, text)

    async def embed_documents(self, texts: list[str]) -> tuple[list[Dense], list[qmodels.SparseVector]]:
        """Dense + sparse vectors for a batch of documents (ingestion path)."""
        return await asyncio.to_thread(self._embed_documents_sync, texts)

    def embed_dense_sync(self, texts: list[str]) -> list[Dense]:
        return [vector.tolist() for vector in self._dense.embed(texts)]

    def _embed_query_sync(self, text: str) -> tuple[Dense, qmodels.SparseVector]:
        dense = self.embed_dense_sync([QUERY_INSTRUCTION + text])[0]
        # query_embed skips BM25's document-length normalisation (queries aren't documents).
        sparse = next(iter(self._sparse.query_embed(text)))
        return dense, _to_qdrant(sparse)

    def _embed_documents_sync(self, texts: list[str]) -> tuple[list[Dense], list[qmodels.SparseVector]]:
        dense = self.embed_dense_sync([PASSAGE_PREFIX + t for t in texts])
        return dense, [_to_qdrant(s) for s in self._sparse.embed(texts)]

    async def aclose(self) -> None:
        # Nothing to release; exists so main.py's lifespan loop can treat all services alike.
        pass


def _to_qdrant(sparse) -> qmodels.SparseVector:
    return qmodels.SparseVector(indices=sparse.indices.tolist(), values=sparse.values.tolist())
