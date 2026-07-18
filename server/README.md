# FeelNima Backend

FastAPI service for emotion-aware movie recommendations: mood inference (or client-supplied emotion), query synthesis, Gemini embeddings, Qdrant vector search, TMDB hydration, LLM reranking, and per-title match reasons.

## Prerequisites

- Python 3.11+
- API keys in `.env` (see `.env.example`): **Gemini**, **TMDB read access token**, **Qdrant** host + API key
- A populated Qdrant collection (run ingestion once before expecting real search results)

## Setup

```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your keys
```

Optional Redis (multi-instance / shared cache + rate limits):

```bash
pip install redis
# Set REDIS_URL in .env
```

## Run the API

```bash
cd server
source .venv/bin/activate
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

Health check (works without calling Gemini/TMDB/Qdrant — only reads env flags):

```bash
curl http://127.0.0.1:8000/health
```

Recommend (requires all keys + ingested corpus):

```bash
curl -X POST http://127.0.0.1:8000/api/recommend \
  -H "Content-Type: application/json" \
  -d '{"query":"slow rainy mystery","emotion_signal":{"primary_emotion":"melancholic","intensity":0.85}}'
```

## Ingestion (build the search corpus)

From `server/` with venv active:

```bash
python scripts/ingest_tmdb.py
python scripts/ingest_tmdb.py --max-ids 50          # small smoke test
python scripts/ingest_tmdb.py --dry-run             # fetch + embed only
```

**Timing:** With default `TMDB_MAX_IDS=1000`, expect many TMDB fetches plus ~10 embedding batches (100 titles each). At `GEMINI_MAX_CONCURRENCY=10`, embedding alone often takes **15–45+ minutes**; do not start testing `/api/recommend` until logs show upserts completing.

Re-runs are idempotent (point ids = TMDB movie ids).

## Pipeline overview

1. **Ingest** (`scripts/ingest_tmdb.py`) — TMDB daily export → metadata → semantic text → Gemini document embeddings → Qdrant upsert.
2. **Request** (`POST /api/recommend`) — cache lookup → emotion (optional override) → synthesize search text → embed query → Qdrant top-k → parallel TMDB hydrate → LLM rerank → parallel vibe reasons → cache response.

## Layout

| Path | Role |
|------|------|
| `src/main.py` | HTTP app, `/health`, `/api/recommend` orchestration |
| `src/schemas.py` | Request/response models |
| `src/services/llm_service.py` | Gemini: emotion, synthesis, embed, rerank, reasons |
| `src/services/vector_db.py` | Qdrant search |
| `src/services/tmdb_client.py` | TMDB hydration |
| `src/cache.py` | Redis or in-memory JSON cache |
| `src/rate_limiter.py` | Concurrency, velocity, daily quota |
| `scripts/ingest_tmdb.py` | Corpus build |
