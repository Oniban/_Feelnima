"""Retrieval tuning sweep (no Gemini needed): which prefix scheme and how much BM25?

    python scripts/tune_retrieval.py      # writes eval/tuning.md

Dense variants are brute-force cosine over the corpus re-embedded locally with
each doc/query prefix scheme, so no re-ingestion is needed to compare them.
BM25 rankings come from the live collection's sparse index (Qdrant applies IDF).
Fusion is weighted RRF: score = 1/(k + rank_dense) + w/(k + rank_bm25).

Caveat: picking the best of ~15 configs on 50 queries overfits a little;
prefer simple configs unless a fancier one wins clearly.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

_SERVER_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_SERVER_ROOT))
os.environ.setdefault("REDIS_URL", "")

import numpy as np  # noqa: E402

from scripts.evaluate import EVAL_DIR, K_NDCG, K_RECALL, load_corpus, mrr, ndcg_at_k, recall_at_k, resolve_labels  # noqa: E402
from scripts.ingest_tmdb import semantic_document  # noqa: E402
from src.config import get_settings  # noqa: E402
from src.logging_config import setup_logging  # noqa: E402
from src.services.embedding_service import QUERY_INSTRUCTION, EmbeddingService  # noqa: E402
from src.services.vector_db import VectorDB  # noqa: E402

DEPTH = 100  # candidates per side fed into fusion
RRF_K = 60
DOC_PREFIXES = {"doc:none": "", "doc:passage": "passage: "}
QUERY_PREFIXES = {"q:none": "", "q:query": "query: ", "q:bge-instr": QUERY_INSTRUCTION}


def fuse(dense: list[int], sparse: list[int], weight: float) -> list[int]:
    scores: dict[int, float] = {}
    for rank, doc in enumerate(dense):
        scores[doc] = scores.get(doc, 0.0) + 1 / (RRF_K + rank + 1)
    for rank, doc in enumerate(sparse):
        scores[doc] = scores.get(doc, 0.0) + weight / (RRF_K + rank + 1)
    return sorted(scores, key=lambda d: -scores[d])


async def main() -> None:
    settings = get_settings()
    setup_logging("WARNING")
    embedder, vector_db = EmbeddingService(settings), VectorDB(settings)
    queries = json.loads((EVAL_DIR / "queries.json").read_text())["queries"]
    corpus = await load_corpus(vector_db)
    resolve_labels(queries, corpus)
    queries = [q for q in queries if q["relevant_ids"]]
    ids = np.array([m["tmdb_id"] for m in corpus])
    texts = [semantic_document(m) for m in corpus]

    def normed(rows: list[list[float]]) -> np.ndarray:
        arr = np.array(rows)
        return arr / np.linalg.norm(arr, axis=1, keepdims=True)

    doc_matrices = {}
    for name, prefix in DOC_PREFIXES.items():
        print(f"Embedding {len(texts)} docs with {name}...", flush=True)
        doc_matrices[name] = normed(embedder.embed_dense_sync([prefix + t for t in texts]))

    rankings: dict[str, dict[str, list[int]]] = {}
    for doc_name, docs in doc_matrices.items():
        for q_name, q_prefix in QUERY_PREFIXES.items():
            qv = normed(embedder.embed_dense_sync([q_prefix + q["query"] for q in queries]))
            scores = qv @ docs.T
            rankings[f"dense {doc_name} {q_name}"] = {
                q["id"]: ids[np.argsort(-row)[:DEPTH]].tolist() for q, row in zip(queries, scores)
            }

    print("Fetching BM25 rankings from Qdrant...", flush=True)
    bm25 = {}
    for q in queries:
        hits = await vector_db.search(await embedder.embed_query(q["query"]), limit=DEPTH, mode="sparse")
        bm25[q["id"]] = [h["payload"]["tmdb_id"] for h in hits]
    rankings["bm25"] = bm25

    def score(config: dict[str, list[int]]) -> tuple[float, float, float]:
        rows = [
            (ndcg_at_k(config[q["id"]], q["relevant_ids"], K_NDCG),
             recall_at_k(config[q["id"]], q["relevant_ids"], K_RECALL),
             mrr(config[q["id"]][:K_RECALL], q["relevant_ids"]))
            for q in queries
        ]
        return tuple(sum(col) / len(col) for col in zip(*rows))  # type: ignore[return-value]

    dense_names = [n for n in rankings if n.startswith("dense")]
    best_dense = max(dense_names, key=lambda n: score(rankings[n])[0])
    for weight in (0.1, 0.25, 0.5, 1.0):
        rankings[f"rrf({best_dense}, bm25 x{weight})"] = {
            q["id"]: fuse(rankings[best_dense][q["id"]], bm25[q["id"]], weight) for q in queries
        }

    results = sorted(((n, *score(r)) for n, r in rankings.items()), key=lambda row: -row[1])
    lines = [
        f"Retrieval-only sweep: {len(corpus)} movies, {len(queries)} labelled queries, "
        f"`{settings.local_embedding_model_id}`; fusion uses the best dense config.",
        "",
        f"| Config | nDCG@{K_NDCG} | Recall@{K_RECALL} | MRR |",
        "|---|---|---|---|",
        *(f"| {n} | {a:.3f} | {b:.3f} | {c:.3f} |" for n, a, b, c in results),
    ]
    (EVAL_DIR / "tuning.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    await vector_db.aclose()


if __name__ == "__main__":
    asyncio.run(main())
