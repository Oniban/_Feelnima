# FeelNima

Emotion-driven RAG movie recommendations.

This monorepo contains:

- `feelnima-backend`: FastAPI service for query synthesis, embeddings, Qdrant search, TMDB hydration, and match reasons.
- `feelnima-frontend`: Next.js client with local browser emotion inference and a recommendation grid.

The backend runs in a useful fallback mode without cloud credentials, which lets frontend work proceed while TMDB, Qdrant, and LLM keys are being provisioned.

## What still needs real credentials

- TMDB Bearer token for live metadata and ingestion.
- Qdrant Cloud URL/API key for vector search.
- Gemini API key for production-grade query synthesis, embeddings, and generated justifications.
- A production client-side FeelNima/ONNX emotion model. The current frontend uses a private local lexicon fallback because the initial `@xenova/transformers` dependency chain raised critical npm audit findings.

## Quick start

Backend:

```powershell
cd feelnima-backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn src.main:app --reload --port 8000
```

```bash
cd feelnima-backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.main:app --reload --port 8000
```

Frontend:

```powershell & bash
cd feelnima-frontend
npm install
npm run dev
```

    cd server && source .venv/bin/activate
    python scripts/ingest_tmdb.py
    python scripts/ingest_tmdb.py --min-popularity 5 --max-ids 2000
    python scripts/ingest_tmdb.py --dry-run   # fetch + embed; skip Qdrant upsert
