# FeelNima — Dual-Engine AI Movie Recommendation System

FeelNima is an emotion-driven movie recommendation engine featuring a **Dual-Engine Architecture** and a futuristic, ASCII-inspired tech UI. Users can land on a unified diagnostic hub to select between **Normal Mode (Local Client ML)** and **RAG Mode (Gemini AI + Qdrant Vector Search)**.

---

## Key Features & Architecture

### 1. Unified Landing Page & System Diagnostics
- **Diagnostics Check**: Upon landing, the system performs real-time status checks for:
  1. **Local ML Model**: Loads local emotion inference engine (`FeelNima-Local-v1.4`).
  2. **Gemini API & RAG Service**: Probes `/api/status` to determine if Gemini AI is online, unconfigured, or rate limited.
- **Mode Access Control**:
  - **Normal Mode**: Always clickable and available (runs 100% locally in browser).
  - **RAG Mode**: Enabled **only** when Gemini API is active and not rate-limited. If Gemini API is rate limited or quota-exhausted, RAG Mode displays a `RATE LIMITED` status badge and guides users to Normal Mode.

### 2. Dual Recommendation Modes
- **Normal Mode (Client-Side Local ML)**:
  - Powered by local client-side emotion lexicon and ONNX inference engine.
  - Zero network latency, offline-ready.
  - Filters curated movie corpus based on primary emotion signals and optional genre targets.
- **RAG Mode (Cloud Neural RAG Pipeline)**:
  - **Stage 1 (Synthesis)**: Gemini LLM transforms user prompt & emotional state into dense cinematic vector queries.
  - **Stage 2 (Embeddings & Retrieval)**: Vector search across 768-dimensional Qdrant movie collection.
  - **Stage 3 (Hydration & Reranking)**: TMDB live hydration + Gemini LLM candidate re-ranking.
  - **Stage 4 (Justification)**: Single-call batched Gemini vibe match justifications explaining *why* each film fits the user's mood.

### 3. Redesigned ASCII Tech UI Blueprint
- Pure dark aesthetic (`bg-black`), frame corner accents (`border-t-2 border-l-2`), ASCII visual canvas (`hero-ascii.tsx`), monospace typography, and LAT/LONG metrics.
- Mode toggle in header allowing seamless navigation between Normal and RAG modes.
- Interactive tech movie cards with rating badges, genre pills, AI match reasons, and Netflix / IMDb redirect modals.

---

## API Endpoints

### Backend (`feelnima-backend` FastAPI)

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/api/status` | `GET` | Returns Gemini API status (`gemini_available`, `is_rate_limited`, `rate_limited_until`) |
| `/api/recommend` | `POST` | Executes full RAG recommendation pipeline |
| `/health` | `GET` | System health check (Qdrant, TMDB, Gemini configurations) |

#### `/api/status` Response Example
```json
{
  "gemini_available": true,
  "is_rate_limited": false,
  "rate_limited_until": null,
  "global_rag_retry_after": null,
  "gemini_configured": true,
  "qdrant_configured": true,
  "tmdb_configured": true
}
```

### RAG Budget Guard

The backend enforces a global uncached RAG cooldown with `GLOBAL_RAG_COOLDOWN_SECONDS` (default `75`). Cache hits return immediately, but cache misses acquire a shared budget key before calling Gemini. Use `REDIS_URL` in production so this budget is shared across deployed instances.

---

## Quick Start Guide

### 1. Start the Backend (`server`)

```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.main:app --reload --port 8000
```

### 2. Start the Frontend (`client`)

```bash
cd client
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) in your browser.

---

## Data Ingestion Script (Optional)

To ingest or update movies into Qdrant vector database:

```bash
cd server
source .venv/bin/activate
python scripts/ingest_tmdb.py --min-popularity 10 --max-ids 1000
```

---

## Tech Stack
- **Frontend**: Next.js 15, React 19, TypeScript, Tailwind CSS, Lucide React, Framer Motion
- **Backend**: FastAPI, PyDantic, Async HTTPX, Qdrant Client, Redis / In-Memory JSON Cache
- **AI Models**: Google Gemini 3.5 Flash, BAAI/bge-base-en-v1.5 embeddings
