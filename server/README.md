# FeelNima Backend

FastAPI service for emotion-aware movie recommendations. It synthesizes a search query from the user's prompt and mood, embeds it, searches Qdrant, hydrates TMDB metadata, and returns movie cards with a generated match reason.

## Run locally

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn src.main:app --reload --port 8000
```

Without API keys the service uses deterministic local fallbacks and sample movies, so `/api/recommend` still works for UI development. For production, set `GEMINI_API_KEY`, TMDB, and Qdrant values in `.env`.
