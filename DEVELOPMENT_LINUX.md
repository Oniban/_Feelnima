# FeelNima Linux Development Setup

This guide gets the project running locally on Linux for development.

## Requirements

- Python 3.11+
- Node.js 20+
- npm
- Git

Optional for real cloud-backed behavior:

- Gemini API key
- TMDB API read access token
- Qdrant Cloud URL and API key

Without those keys, the backend still runs with deterministic fallback data so the frontend can be developed.

## 1. Clone And Enter The Project

```bash
git clone <your-repo-url>
cd <repo-name>
```

If you are already inside this workspace, the important folders are:

```text
feelnima-backend/
feelnima-frontend/
```

## 2. Start The Backend

```bash
cd feelnima-backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
uvicorn src.main:app --reload --host 127.0.0.1 --port 8000
```

Check that it is alive:

```bash
curl http://127.0.0.1:8000/health
```

Expected fallback-mode response:

```json
{
  "status": "ok",
  "environment": "development",
  "qdrant_configured": false,
  "tmdb_configured": false,
  "gemini_configured": false
}
```

## 3. Configure Real Backend Secrets

Edit `feelnima-backend/.env`:

```ini
FASTAPI_ENV=development
PORT=8000
FRONTEND_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

TMDB_API_READ_ACCESS_TOKEN=your_tmdb_bearer_token
QDRANT_HOST=https://your-qdrant-cluster-url
QDRANT_API_KEY=your_qdrant_key
QDRANT_COLLECTION=movies_corpus

GEMINI_API_KEY=your_gemini_key
EMBEDDING_MODEL_ID=gemini-embedding-2
EMBEDDING_DIMENSIONS=768
LLM_MODEL_ID=gemini-3.5-flash
```

Restart `uvicorn` after changing `.env`.

## 4. Start The Frontend

In a second terminal:

```bash
cd feelnima-frontend
npm install
cp .env.local.example .env.local
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Open:

```text
http://127.0.0.1:3000
```

The frontend sends requests to `/api/recommend`, and Next.js rewrites that request to the backend URL from `NEXT_PUBLIC_BACKEND_URL`.

## 5. Test The Recommendation API

```bash
curl -X POST "http://127.0.0.1:8000/api/recommend" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "slow rainy mystery",
    "emotion_signal": {
      "primary_emotion": "melancholic",
      "intensity": 0.85
    }
  }'
```

If no real keys are configured, you should still get sample movie results.

## 6. Run The TMDB Ingestion Pipeline

Only run this after configuring TMDB, Gemini, and Qdrant.

```bash
cd feelnima-backend
source .venv/bin/activate
python scripts/ingest_tmdb.py
```

For a small smoke test:

```bash
INGEST_MAX_IDS=25 python scripts/ingest_tmdb.py
```

The script:

- Downloads the daily TMDB movie ID export.
- Filters popular, non-adult movies.
- Fetches detailed TMDB metadata.
- Builds semantic documents.
- Generates Gemini embeddings.
- Upserts vectors and payloads into Qdrant.

## 7. Useful Commands

Backend syntax check:

```bash
cd feelnima-backend
python -m compileall src scripts
```

Frontend production build:

```bash
cd feelnima-frontend
npm run build
```

Frontend audit:

```bash
cd feelnima-frontend
npm audit --omit=dev
```

## Known Dev Notes

- The current frontend emotion detector is a local lexicon fallback.
- The original plan mentioned `@xenova/transformers`, but that dependency chain raised critical npm audit findings, so it is intentionally not installed.
- Real recommendations require Qdrant to be populated by `scripts/ingest_tmdb.py`.
- Gemini Embedding 2 vectors are configured at 768 dimensions. If this changes, recreate or re-embed the Qdrant collection.
