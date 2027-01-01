# FeelNima — Dual-Engine AI Movie Recommendation System

FeelNima is an emotion-driven movie recommendation engine featuring a **Dual-Engine Architecture** and a futuristic, ASCII-inspired tech UI. Users land on a unified diagnostic hub to select between **Normal Mode (Local Client ML)** and **RAG Mode (Gemini AI + Qdrant Vector Search)**.

> **Where it started:** [First-Rag](https://github.com/Oniban/First-Rag), a terminal movie search engine with a hand-written BM25 index and rank fusion. Hybrid search won there and lost here; see [Evaluation](#evaluation).

---

## Table of Contents

- [Prerequisites](#prerequisites)
- [Quick Start with Docker (Recommended)](#quick-start-with-docker-recommended)
- [Quick Start without Docker](#quick-start-without-docker)
- [Setting Up on a New Machine (Ingest, Eval, GPU)](#setting-up-on-a-new-machine-ingest-eval-gpu)
- [Environment Variables](#environment-variables)
- [Key Features & Architecture](#key-features--architecture)
- [API Endpoints](#api-endpoints)
- [Data Ingestion (Optional)](#data-ingestion-optional)
- [Deployment Guide](#deployment-guide)
- [Troubleshooting](#troubleshooting)
- [Tech Stack](#tech-stack)

---

## Prerequisites

| Tool | Version | Notes |
| :--- | :--- | :--- |
| **Docker** & **Docker Compose** | Docker ≥ 20, Compose v2+ | Required for Docker setup |
| **Node.js** | ≥ 20 | Only needed for local (non-Docker) frontend |
| **Python** | ≥ 3.11 | Only needed for local (non-Docker) backend |
| **Git** | any | To clone the repo |

You will also need API keys for the following services:

| Service | Where to get it | Required? |
| :--- | :--- | :--- |
| **Google Gemini API** | [Google AI Studio](https://aistudio.google.com/apikey) | ✅ Yes |
| **TMDB API** | [TMDB Settings → API](https://www.themoviedb.org/settings/api) | ✅ Yes |
| **Qdrant Cloud** | [Qdrant Cloud Console](https://cloud.qdrant.io/) | ✅ Yes |
| **Redis** | [Upstash](https://upstash.com/) / [Redis Cloud](https://redis.io/cloud/) | ❌ Optional (in-memory fallback) |

---

## Quick Start with Docker (Recommended)

This is the easiest way to run FeelNima. You don't need Node.js or Python installed — just Docker.

### 1. Clone the repository

```bash
git clone https://github.com/Oniban/_Feelnima.git
cd _Feelnima
```

### 2. Create your environment file

Copy the example `.env` and fill in your API keys:

```bash
cp .env.example .env   # if .env.example exists, or create manually:
```

Create/edit the `.env` file in the **project root** with the following:

```env
# ── Required ────────────────────────────────────────────
GEMINI_API_KEY=your_gemini_api_key
TMDB_API_READ_ACCESS_TOKEN=your_tmdb_v4_read_access_token
QDRANT_HOST=https://your-cluster-id.cloud.qdrant.io:6333
QDRANT_API_KEY=your_qdrant_api_key

# ── Optional (have sensible defaults) ──────────────────
QDRANT_COLLECTION=movies_hybrid
REDIS_URL=                              # leave blank for in-memory cache
FRONTEND_ORIGINS=http://localhost:3000
NEXT_PUBLIC_BACKEND_URL=http://server:8000
```

> **Important:** Replace placeholder values with your actual keys. The `NEXT_PUBLIC_BACKEND_URL` should stay as `http://server:8000` for Docker Compose (the services communicate internally via Docker networking).

### 3. Build and start

```bash
docker compose up --build -d
```

This builds both containers from source and starts them in the background.

### 4. Open in your browser

| Service | URL |
| :--- | :--- |
| **Frontend** | [http://localhost:3000](http://localhost:3000) |
| **Backend API** | [http://localhost:8000](http://localhost:8000) |
| **Health Check** | [http://localhost:8000/health](http://localhost:8000/health) |

### 5. Stop the services

```bash
docker compose down
```

### Useful Docker commands

```bash
# View live logs
docker compose logs -f

# View logs for a specific service
docker compose logs -f client
docker compose logs -f server

# Rebuild after code changes
docker compose up --build -d

# Full reset (remove volumes and images)
docker compose down --rmi all --volumes
```

---

## Quick Start without Docker

### 1. Start the Backend

```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Create server/.env from server/.env.example and fill in your keys
cp .env.example .env

uvicorn src.main:app --reload --port 8000
```

### 2. Start the Frontend

```bash
cd client
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) in your browser.

> **Note:** The frontend proxies `/api/*` to `NEXT_PUBLIC_BACKEND_URL`, which defaults to `http://localhost:8000`, so no `client/.env` is needed locally. Optionally set `NEXT_PUBLIC_TMDB_API_KEY` (a read-only TMDB v3 key) in `client/.env` to give Normal Mode live TMDB results; without it Normal Mode uses the bundled corpus.

---

## Setting Up on a New Machine (Ingest, Eval, GPU)

Use this to move the heavy jobs (building the vector index, running the evaluation) to a stronger machine. Qdrant, TMDB and Gemini are all cloud services, so any machine with the same keys works against the same index.

### 1. Clone and install the backend

```bash
git clone https://github.com/Oniban/_Feelnima.git
cd _Feelnima/server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install pytest   # for the test suite
```

### 2. Configure `server/.env`

```bash
cp .env.example .env
```

Fill in `GEMINI_API_KEY`, `TMDB_API_READ_ACCESS_TOKEN`, `QDRANT_HOST`, `QDRANT_API_KEY`, and make sure:

```env
QDRANT_COLLECTION=movies_hybrid   # named dense + BM25 vectors; the old movies_corpus collection won't work
REDIS_URL=                        # leave empty unless you have a reachable Redis; in-memory cache is used instead
```

### 3. (Optional) Use an NVIDIA GPU for embeddings

Only the dense BGE model runs on the GPU (BM25 is plain tokenization). BGE-base needs well under 1 GB of VRAM, so any recent NVIDIA card with 4 GB+ (e.g. an RTX 3050 6 GB) is plenty. Requires an NVIDIA driver plus CUDA 12 and cuDNN 9, which current `onnxruntime-gpu` builds expect. Swap the ONNX runtime for the GPU build; don't install both:

```bash
pip uninstall -y fastembed onnxruntime
pip install fastembed-gpu==0.8.0
```

Check that ONNX Runtime can see the GPU; the list must include `CUDAExecutionProvider`:

```bash
python -c "import onnxruntime as ort; print(ort.get_available_providers())"
```

Then add `EMBEDDING_USE_GPU=true` to `server/.env`. If CUDA isn't set up correctly, embedding silently falls back to the CPU, which still works, just slower. On a modern laptop CPU (e.g. a 12th-gen Intel HX) the CPU path is also fine.

> **Windows:** activate the venv with `.venv\Scripts\activate` instead of `source .venv/bin/activate`; the other commands are the same. Vectors made on a GPU are compatible with queries embedded on a CPU (same model), so the deployed backend can stay CPU-only.

A GPU is a nice-to-have, not a requirement: the corpus is ~1,200 movies and a CPU-only ingest takes roughly 10 minutes on a laptop, as long as nothing else heavy (dev servers, builds) is running.

### 4. Build or top up the vector index

```bash
python scripts/ingest_tmdb.py --max-ids 3000
```

- Takes every TMDB movie with popularity ≥ 10 (about 1,200 today; `--max-ids` is a cap, not a target), keeping the most popular first.
- Safe to re-run: points are upserted by TMDB id. If the log ends with `N batch(es) failed`, re-run the same command to fill them in.

Check the point count afterwards:

```bash
python -c "import asyncio; from src.config import get_settings; from qdrant_client import AsyncQdrantClient as C; s=get_settings(); print(asyncio.run(C(url=s.qdrant_host, api_key=s.qdrant_api_key).count(s.qdrant_collection)).count)"
```

### 5. Run the evaluation

```bash
python scripts/evaluate.py
```

- Prints a warning for any labelled title that isn't in the index (re-run step 4 if many are missing).
- Makes about 100 Gemini calls the first time (one synthesis + one rerank per query) and caches them in `eval/llm_cache.json`, so re-runs are free and repeatable. Delete that file to re-query Gemini.
- Writes `eval/results.md` (the summary table) and `eval/per_query.json`. Paste the table into the [Evaluation](#evaluation) section below.
- If the log shows `Reranking call failed` or `Query synthesis failed`, Gemini fell back for that query; delete `eval/llm_cache.json` and re-run when Gemini is healthy so fallbacks aren't cached as results.

### 6. Run the tests and the app

```bash
python -m pytest tests -q                      # backend, uses fakes (no API calls)
uvicorn src.main:app --port 8000               # backend
cd ../client && npm install && npm run dev     # frontend on http://localhost:3000
```

---

## Environment Variables

### Root `.env` (used by Docker Compose)

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `GEMINI_API_KEY` | ✅ | — | Google Gemini API key |
| `TMDB_API_READ_ACCESS_TOKEN` | ✅ | — | TMDB v4 Read Access Token (long JWT starting with `eyJ`) |
| `QDRANT_HOST` | ✅ | — | Qdrant cluster URL (e.g. `https://xxx.cloud.qdrant.io:6333`) |
| `QDRANT_API_KEY` | ✅ | — | Qdrant Cloud API key |
| `QDRANT_COLLECTION` | ❌ | `movies_hybrid` | Name of the Qdrant vector collection |
| `REDIS_URL` | ❌ | — | Redis connection URL; leave empty for in-memory cache |
| `FRONTEND_ORIGINS` | ❌ | `http://localhost:3000` | Allowed CORS origins (comma-separated) |
| `NEXT_PUBLIC_BACKEND_URL` | ❌ | `http://server:8000` | Backend URL the frontend uses |

See [`server/.env.example`](server/.env.example) for the full list of backend-specific tuning variables (rate limits, cache TTLs, model IDs, concurrency caps).

---

## Key Features & Architecture

### 1. Unified Landing Page & System Diagnostics
- The landing page checks the RAG API configuration and cooldown via `/api/status`.
- **Mode Access Control**:
  - **Normal Mode**: Always clickable and available (runs 100% locally in browser).
  - **RAG Mode**: Enabled **only** when Gemini API is active and not rate-limited. If Gemini API is rate limited or quota-exhausted, RAG Mode displays a `RATE LIMITED` status badge and guides users to Normal Mode.

### 2. Dual Recommendation Modes
- **Normal Mode (Client-Side Local ML)**:
  - Classifies emotions in the browser with [8-bit DistilBERT via Transformers.js and ONNX](https://huggingface.co/forkjoin-ai/distilbert-base-uncased-emotion-onnx). Keyword-based emotion detection is available while the model downloads or if it fails to load.
  - Ranks the bundled catalog and optional live TMDB results using the prompt, detected mood, and genre. Anime prompts use Japanese animation when querying TMDB.
- **RAG Mode (Cloud Neural RAG Pipeline)**:
  - **Stage 1 (Synthesis)**: Gemini LLM transforms user prompt & emotional state into dense cinematic vector queries.
  - **Stage 2 (Embeddings & Retrieval)**: Vector search across 768-dimensional Qdrant movie collection.
  - **Stage 3 (Hydration & Reranking)**: TMDB live hydration + Gemini LLM candidate re-ranking.
  - **Stage 4 (Justification)**: Single-call batched Gemini vibe match justifications explaining *why* each film fits the user's mood.

### 3. ASCII Tech UI
- Pure dark aesthetic, frame corner accents, ASCII visual canvas, monospace typography, and LAT/LONG metrics.
- Mode toggle in header allowing seamless navigation between Normal and RAG modes.
- Interactive tech movie cards with rating badges, genre pills, AI match reasons, and Netflix / IMDb redirect modals.

---

## API Endpoints

### Backend (`feelnima-backend` FastAPI)

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/api/status` | `GET` | Returns Gemini API status (`gemini_available`, `is_rate_limited`, `gemini_retry_after`) |
| `/api/recommend` | `POST` | Executes full RAG recommendation pipeline, returns JSON |
| `/api/recommend/stream` | `POST` | Same pipeline as Server-Sent Events: `stage` → `meta` → `results` → `reasons` → `done` (or `error`), with `: keepalive` comments every 15s |
| `/api/feedback` | `POST` | Thumbs up/down `{tmdb_id, emotion, vote: 1 \| -1}`; one vote per client per movie/emotion, re-ranks future results |
| `/metrics` | `GET` | Prometheus metrics: per-stage latency, cache hit/miss, HTTP latency by route |
| `/health` | `GET` | System health check (Qdrant, TMDB, Gemini configurations) |

#### `/api/status` Response Example
```json
{
  "gemini_available": true,
  "is_rate_limited": false,
  "gemini_retry_after": null,
  "global_rag_retry_after": null,
  "gemini_configured": true,
  "qdrant_configured": true,
  "tmdb_configured": true
}
```

### RAG Budget Guard

The backend enforces a global uncached RAG cooldown with `GLOBAL_RAG_COOLDOWN_SECONDS` (default `75`). Cache hits return immediately, but cache misses acquire a shared budget key before calling Gemini. Use `REDIS_URL` in production so this budget is shared across deployed instances. Each Gemini call has a `GEMINI_TIMEOUT_SECONDS` deadline (default `5`, including retries). When it expires, the pipeline can use the original query, the vector ranking, or omit explanations, depending on the stage.

---

## Retrieval Pipeline

1. **Emotion detection** in the browser (DistilBERT, ONNX via transformers.js).
2. **Query synthesis**: Gemini rewrites the mood + request into a dense search paragraph.
3. **Dense retrieval**: BGE-base vectors in Qdrant (`passage: `-prefixed documents, BGE query instruction). BM25 sparse vectors are indexed too, and `RETRIEVAL_MODE=hybrid` fuses them with Reciprocal Rank Fusion, but the eval below showed BM25 hurting on mood queries, so `dense` is the default.
4. **Hydration** of the top 20 from TMDB (cached).
5. **LLM rerank** of the candidates for the user's query and mood, then a **feedback nudge** from thumbs up/down votes for that emotion.
6. **Vibe reasons**: one batched Gemini call writes a one-line justification per movie, streamed to the UI after the results.

## Evaluation

`server/scripts/evaluate.py` scores each pipeline stage on a labelled query set (`server/eval/queries.json`) against the live index:

```bash
cd server && .venv/bin/python scripts/evaluate.py   # writes eval/results.md
```

Metrics: nDCG@10, Recall@20, MRR over 50 queries and 1,194 movies. Retrieval results (`eval/results.md`):

| Config | nDCG@10 | Recall@20 | MRR |
|---|---|---|---|
| Original setup: dense, `query:`/`passage:` prefixes | 0.397 | 0.546 | 0.572 |
| **Production: dense, `passage:` docs + BGE query instruction** | **0.411** | **0.558** | **0.610** |
| BM25 only | 0.159 | 0.243 | 0.302 |
| Hybrid (dense + BM25, RRF) | 0.339 | 0.466 | 0.523 |

**What the eval changed.** Hybrid dense + BM25 search looked like the obvious upgrade and briefly shipped, but measured lower: its first version scored 0.301, a 24% drop from the original 0.397. Short mood queries share few exact words with plot summaries, so BM25 is weak here, and fusing it pulls good dense results down. `scripts/tune_retrieval.py` swept document/query prefixes and BM25 fusion weights (`eval/tuning.md`): every BM25 weight hurt, and the document-side `passage: ` prefix mattered most (+0.04 to +0.07 nDCG@10). Production now uses the winning dense config: **+37% nDCG@10 over the hybrid setup**. The gain over the original setup (+0.014) is within noise for 50 queries.

**Not measured yet:** Gemini query synthesis and rerank. The first run hit the Gemini free-tier daily quota, so every LLM call fell back; those rows were discarded rather than reported. Run `python scripts/evaluate.py` (without `--skip-llm`) once quota is available; it stops instead of scoring fallbacks.

> The 50 queries and 368 relevance labels in `eval/queries.json` are silver-standard: written by an LLM from film knowledge, using only titles in the index, before looking at any system output. Review them before quoting numbers. Picking the best of 11 configs on 50 queries also overfits slightly.

## Data Ingestion (Optional)

To ingest or update movies into Qdrant vector database (creates the hybrid `movies_hybrid` collection if missing):

```bash
cd server
source .venv/bin/activate
python scripts/ingest_tmdb.py --min-popularity 10 --max-ids 3000
```

---

## Deployment Guide

### Option 1: Docker Compose (Self-Hosted)

Use the [Quick Start with Docker](#quick-start-with-docker-recommended) instructions above. This works on any machine (local, VPS, cloud VM) with Docker installed:

```bash
git clone https://github.com/Oniban/_Feelnima.git
cd _Feelnima
# create .env with your API keys (see above)
docker compose up --build -d
```

#### Building & Running Containers Individually

```bash
# Backend container
docker build -t feelnima-backend ./server
docker run -d -p 8000:8000 --env-file ./.env feelnima-backend

# Frontend container
docker build -t feelnima-frontend ./client \
  --build-arg NEXT_PUBLIC_BACKEND_URL=http://localhost:8000
docker run -d -p 3000:3000 \
  -e NEXT_PUBLIC_BACKEND_URL=http://localhost:8000 \
  feelnima-frontend
```

### Option 2: Vercel (Frontend) + Render / Railway / Fly.io / GCP Cloud Run (Backend)

#### 1. Backend Deployment (Render / Railway / GCP Cloud Run)
1. **Repository Setup**: Point your hosting service to the `/server` directory.
2. **Build & Start Commands**:
   - Build: `pip install -r requirements.txt`
   - Start: `uvicorn src.main:app --host 0.0.0.0 --port $PORT`
3. **Environment Variables**: Set `GEMINI_API_KEY`, `TMDB_API_READ_ACCESS_TOKEN`, `QDRANT_HOST`, `QDRANT_API_KEY`, `QDRANT_COLLECTION`, `REDIS_URL` (optional), and `FRONTEND_ORIGINS` (set to your Vercel domain).

#### 2. Frontend Deployment (Vercel)
1. **Import Repository**: Connect your GitHub repository to Vercel and set Root Directory to `client`.
2. **Framework Preset**: Next.js (automatically detected).
3. **Environment Variables**:
   - `NEXT_PUBLIC_BACKEND_URL`: URL of your deployed backend (e.g., `https://feelnima-backend.onrender.com`).
4. **Deploy**: Trigger deployment.

---

## Troubleshooting

### 1. High Initial Latency / `[Error: socket hang up] { code: 'ECONNRESET' }`
- **Cause**: On cold start, the backend downloads the `BAAI/bge-base-en-v1.5` local embedding model (~219MB) from Hugging Face and initializes FastEmbed. If combined with upstream retries (e.g. Gemini 503), response time can exceed 30–50s, causing proxy socket timeouts.
- **Solution**: The backend automatically pre-warms the embedding model at server startup. For production, ensure your backend server has sufficient memory (>= 1GB RAM) and persistent disk or pre-baked Docker image.

### 2. `redis.exceptions.ConnectionError: max number of clients reached`
- **Cause**: Concurrent request pipelines attempting to open more connections than allowed by your Redis tier.
- **Solution**: `RedisCache` is configured with connection pooling (`max_connections=20`). Ensure your Redis provider supports sufficient client connections or fallback to in-memory caching.

### 3. Gemini API 503 / 429 Errors
- **Cause**: Gemini API free tier rate limits or temporary service overload.
- **Solution**: The backend automatically handles retryable 503 errors with exponential backoff and enforces `GLOBAL_RAG_COOLDOWN_SECONDS` (default 75s) to stay within Gemini quota limits.

### 4. `onnxruntime-node` Timeout During Docker Build
- **Cause**: The `@huggingface/transformers` package pulls `onnxruntime-node`, whose post-install script downloads a ~200MB GPU binary from `api.nuget.org`. This can time out in restricted network environments.
- **Solution**: The project uses npm `overrides` in `client/package.json` to substitute `onnxruntime-node` with an empty package. The frontend uses `onnxruntime-web` for browser-side inference, so the Node.js variant is not needed.

---

## Tech Stack

- **Frontend**: Next.js 15, React 19, TypeScript, Tailwind CSS, Lucide React, Framer Motion, @huggingface/transformers (ONNX Web Runtime)
- **Backend**: FastAPI, Pydantic, Async HTTPX, Qdrant Client, FastEmbed (ONNX), Redis / In-Memory Cache
- **AI Models**: DistilBERT for browser emotion detection, BAAI/bge-base-en-v1.5 for retrieval embeddings, and Gemini 3.5 Flash-Lite for rewriting, reranking, and explanations.
- **Infrastructure**: Docker, Docker Compose

---

## License

This project is open source. See the repository for license details.
