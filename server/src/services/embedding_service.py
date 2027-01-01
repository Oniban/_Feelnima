# Local embedding generation via FastEmbed (Qdrant's own ONNX-based embedding library)
from __future__ import annotations

import asyncio
from functools import lru_cache

from fastembed import SparseTextEmbedding, TextEmbedding
from fastembed.common.model_description import ModelSource, PoolingType
from huggingface_hub import snapshot_download
from huggingface_hub.errors import LocalEntryNotFoundError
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
COMPACT_MODEL_ID = "Xenova/bge-base-en-v1.5"
COMPACT_MODEL_REVISION = "4d6cd88e18e51a5e020c2c305726d76ada9c03cf"
COMPACT_MODEL_FILE = "onnx/model_quantized.onnx"

Dense = list[float]


@lru_cache(maxsize=1)
def compact_model_path() -> str:
    """Load the pinned 8-bit BGE export for low-memory deployments."""
    files = [
        "config.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "special_tokens_map.json",
        COMPACT_MODEL_FILE,
    ]
    try:
        path = snapshot_download(
            COMPACT_MODEL_ID, revision=COMPACT_MODEL_REVISION, allow_patterns=files, local_files_only=True
        )
    except LocalEntryNotFoundError:
        path = snapshot_download(COMPACT_MODEL_ID, revision=COMPACT_MODEL_REVISION, allow_patterns=files)

    TextEmbedding.add_custom_model(
        model=COMPACT_MODEL_ID,
        pooling=PoolingType.CLS,
        normalization=True,
        sources=ModelSource(hf=COMPACT_MODEL_ID),
        dim=768,
        model_file=COMPACT_MODEL_FILE,
    )
    return path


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
        if settings.local_embedding_model_id == COMPACT_MODEL_ID:
            self._dense = TextEmbedding(
                model_name=COMPACT_MODEL_ID,
                providers=providers,
                threads=1,
                specific_model_path=compact_model_path(),
            )
        else:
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
