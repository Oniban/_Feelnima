"""Offline retrieval evaluation: ablates each stage of the RAG pipeline.

    python scripts/evaluate.py            # writes eval/results.md + eval/per_query.json

Labels live in eval/queries.json as "Title (Year)" strings and are resolved
against the live Qdrant collection, so the eval always scores the real index.
Gemini outputs (query synthesis, rerank) are cached in eval/llm_cache.json so
re-runs are free and deterministic; delete that file to re-query Gemini.

Configs, each adding one thing over the previous:
  dense_e5_prefix  BGE dense with the old "query: "/"passage: " prefixes (brute force, local)
  dense            BGE dense with the correct query instruction (Qdrant)
  bm25             keyword-only sparse search (Qdrant)
  hybrid           dense + BM25 fused with RRF (Qdrant)
  hybrid+synth     hybrid on the Gemini-synthesized query (the production retrieval input)
  hybrid+synth+rerank  + Gemini rerank of the top 20 (the full production ranking)
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import sys
from pathlib import Path

_SERVER_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_SERVER_ROOT))
os.environ.setdefault("REDIS_URL", "")  # never touch the shared cache from an eval run

import numpy as np  # noqa: E402

from scripts.ingest_tmdb import semantic_document  # noqa: E402
from src.config import get_settings  # noqa: E402
from src.logging_config import get_logger, setup_logging  # noqa: E402
from src.schemas import EmotionSignal  # noqa: E402
from src.services.embedding_service import EmbeddingService  # noqa: E402
from src.services.llm_service import LLMService  # noqa: E402
from src.services.vector_db import VectorDB  # noqa: E402

logger = get_logger("evaluate")
EVAL_DIR = _SERVER_ROOT / "eval"
K_NDCG, K_RECALL = 10, 20


# ---------- metrics (binary relevance) ----------
def ndcg_at_k(ranked: list[int], relevant: set[int], k: int) -> float:
    dcg = sum(1 / math.log2(i + 2) for i, doc in enumerate(ranked[:k]) if doc in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return dcg / ideal if ideal else 0.0


def recall_at_k(ranked: list[int], relevant: set[int], k: int) -> float:
    return len(set(ranked[:k]) & relevant) / len(relevant) if relevant else 0.0


def mrr(ranked: list[int], relevant: set[int]) -> float:
    return next((1 / (i + 1) for i, doc in enumerate(ranked) if doc in relevant), 0.0)


# ---------- Gemini disk cache ----------
class LLMCache:
    def __init__(self, path: Path):
        self.path = path
        self.data: dict = json.loads(path.read_text()) if path.exists() else {}

    async def get_or_call(self, key_parts: list[str], call):
        key = hashlib.sha256("\x1f".join(key_parts).encode()).hexdigest()[:20]
        if key not in self.data:
            self.data[key] = await call()
            self.path.write_text(json.dumps(self.data, indent=1))
        return self.data[key]


async def load_corpus(vector_db: VectorDB) -> list[dict]:
    points, offset = [], None
    while True:
        batch, offset = await vector_db.client.scroll(
            vector_db.settings.qdrant_collection, limit=500, offset=offset, with_payload=True
        )
        points.extend(p.payload for p in batch if p.payload)
        if offset is None:
            return points


def resolve_labels(queries: list[dict], corpus: list[dict]) -> list[str]:
    by_label = {f"{m['title']} ({(m.get('release_date') or '')[:4]})".lower(): m["tmdb_id"] for m in corpus}
    missing = []
    for q in queries:
        q["relevant_ids"] = set()
        for label in q["relevant"]:
            tmdb_id = by_label.get(label.lower())
            if tmdb_id is None:
                missing.append(f"{q['id']}: {label}")
            else:
                q["relevant_ids"].add(tmdb_id)
    return missing


async def main() -> None:
    settings = get_settings()
    setup_logging("WARNING")
    queries = json.loads((EVAL_DIR / "queries.json").read_text())["queries"]
    embedder, vector_db, llm = EmbeddingService(settings), VectorDB(settings), LLMService(settings)
    llm_cache = LLMCache(EVAL_DIR / "llm_cache.json")

    corpus = await load_corpus(vector_db)
    missing = resolve_labels(queries, corpus)
    if missing:
        print(f"WARNING: {len(missing)} labels not in the corpus (ignored):\n  " + "\n  ".join(missing))
    queries = [q for q in queries if q["relevant_ids"]]
    print(f"Corpus: {len(corpus)} movies | queries with labels: {len(queries)}")

    # Old-prefix baseline: re-embed the corpus the way the previous ingestion did.
    print("Embedding corpus with the old E5-style prefixes for the baseline...")
    docs = np.array(embedder.embed_dense_sync(["passage: " + semantic_document(m) for m in corpus]))
    docs /= np.linalg.norm(docs, axis=1, keepdims=True)
    corpus_ids = [m["tmdb_id"] for m in corpus]
    by_id = {m["tmdb_id"]: m for m in corpus}

    def legacy_dense(query: str) -> list[int]:
        q = np.array(embedder.embed_dense_sync(["query: " + query])[0])
        scores = docs @ (q / np.linalg.norm(q))
        return [corpus_ids[i] for i in np.argsort(-scores)[:K_RECALL]]

    async def search(query: str, mode: str) -> list[int]:
        hits = await vector_db.search(await embedder.embed_query(query), limit=K_RECALL, mode=mode)  # type: ignore[arg-type]
        return [h["payload"]["tmdb_id"] for h in hits]

    configs = ["dense_e5_prefix", "dense", "bm25", "hybrid", "hybrid+synth", "hybrid+synth+rerank"]
    rankings: dict[str, dict[str, list[int]]] = {c: {} for c in configs}
    # Gemini dominates runtime (seconds per call), so run a few queries at once.
    gemini_slots = asyncio.Semaphore(4)
    done = 0

    async def run_query(q: dict) -> None:
        nonlocal done
        emotion = EmotionSignal(primary_emotion=q["emotion"], intensity=0.7)
        rankings["dense_e5_prefix"][q["id"]] = legacy_dense(q["query"])
        rankings["dense"][q["id"]] = await search(q["query"], "dense")
        rankings["bm25"][q["id"]] = await search(q["query"], "sparse")
        rankings["hybrid"][q["id"]] = await search(q["query"], "hybrid")

        async with gemini_slots:
            synth = await llm_cache.get_or_call(
                ["synth", settings.llm_model_id, q["query"], q["emotion"]],
                lambda: llm.synthesize_search_query(q["query"], emotion),
            )
            synth_ranked = await search(synth, "hybrid")
            rankings["hybrid+synth"][q["id"]] = synth_ranked
            candidates = [
                {"tmdb_id": i, "title": by_id[i]["title"], "overview": by_id[i].get("overview", "")}
                for i in synth_ranked
            ]
            rankings["hybrid+synth+rerank"][q["id"]] = await llm_cache.get_or_call(
                ["rerank", settings.llm_model_id, q["query"], q["emotion"], ",".join(map(str, synth_ranked))],
                lambda: llm.rerank(q["query"], emotion, candidates),
            )
        done += 1
        print(f"[{done}/{len(queries)}] {q['query'][:60]}", flush=True)

    await asyncio.gather(*(run_query(q) for q in queries))

    unchanged = sum(rankings["hybrid+synth+rerank"][q["id"]] == rankings["hybrid+synth"][q["id"]] for q in queries)
    rows, per_query = [], {}
    for c in configs:
        scores = [
            (ndcg_at_k(rankings[c][q["id"]], q["relevant_ids"], K_NDCG),
             recall_at_k(rankings[c][q["id"]], q["relevant_ids"], K_RECALL),
             mrr(rankings[c][q["id"]], q["relevant_ids"]))
            for q in queries
        ]
        rows.append((c, *(sum(col) / len(col) for col in zip(*scores))))
        per_query[c] = {q["id"]: s for q, s in zip(queries, scores)}

    table = [
        f"Corpus: {len(corpus)} movies in `{settings.qdrant_collection}` | {len(queries)} labelled queries | "
        f"LLM: `{settings.llm_model_id}` | embeddings: `{settings.local_embedding_model_id}` + BM25",
        "",
        # Rerank returns its input unchanged when Gemini fails, so report it rather than hide it.
        f"Rerank left the order unchanged for {unchanged}/{len(queries)} queries "
        "(Gemini failure fallback, or the model agreeing with retrieval).",
        "",
        f"| Config | nDCG@{K_NDCG} | Recall@{K_RECALL} | MRR |",
        "|---|---|---|---|",
        *(f"| {c} | {n:.3f} | {r:.3f} | {m:.3f} |" for c, n, r, m in rows),
    ]
    (EVAL_DIR / "results.md").write_text("\n".join(table) + "\n")
    (EVAL_DIR / "per_query.json").write_text(json.dumps(per_query, indent=1))
    print("\n".join(table))
    await vector_db.aclose()
    await llm.aclose()


if __name__ == "__main__":
    asyncio.run(main())
