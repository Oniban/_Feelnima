# Understanding The FeelNima Project

This guide explains what the project does, how the pieces connect, and which files to read first.

## Big Picture

FeelNima is an emotion-aware movie recommendation system.

The intended flow is:

```text
User query in browser
  -> local emotion detection
  -> POST /api/recommend
  -> Gemini query synthesis
  -> Gemini embedding
  -> Qdrant vector search
  -> TMDB metadata hydration
  -> Gemini vibe-match explanation
  -> movie cards in the UI
```

The backend also has fallback behavior so the project works before cloud credentials are added.

## Reading Roadmap

Read the project in this order.

## 1. Start With The API Contract

File:

```text
feelnima-backend/src/schemas.py
```

This file defines the shape of the system:

- `EmotionSignal`: mood label and intensity.
- `RecommendationRequest`: user query, emotion signal, optional target genre.
- `MovieRecommendation`: one hydrated movie card.
- `RecommendationResponse`: synthesized query plus result list.

Read this first because every frontend and backend feature revolves around these request/response objects.

## 2. Then Read The Backend Entry Point

File:

```text
feelnima-backend/src/main.py
```

This is where the main recommendation feature is assembled.

The key route is:

```text
POST /api/recommend
```

Inside that route, the backend:

1. Synthesizes a richer search query from the raw query and emotion.
2. Embeds the synthesized query.
3. Searches Qdrant.
4. Hydrates each result with TMDB metadata.
5. Adds a generated vibe-match reason.
6. Returns validated JSON to the frontend.

If you want to understand how the feature works end to end, this is the most important file.

## 3. Understand Gemini Usage

File:

```text
feelnima-backend/src/services/llm_service.py
```

This service owns all Gemini-related behavior:

- Search query synthesis.
- Embedding generation.
- Vibe-match reason generation.
- Deterministic fallback embeddings when `GEMINI_API_KEY` is missing.

Important methods:

- `synthesize_search_query`
- `embed_texts`
- `build_vibe_reason`

This is the file to change if you want to tune prompts, change Gemini models, adjust embedding dimensions, or improve fallback behavior.

## 4. Understand Vector Search

File:

```text
feelnima-backend/src/services/vector_db.py
```

This wraps Qdrant.

In production, it searches the `movies_corpus` collection.

In local fallback mode, it returns sample movie IDs so the app still works without Qdrant.

Look here when changing:

- Collection name.
- Qdrant filtering.
- Search result limit.
- Genre filter behavior.
- Vector DB fallback behavior.

## 5. Understand TMDB Hydration

File:

```text
feelnima-backend/src/services/tmdb_client.py
```

Qdrant should stay lightweight. It stores IDs and searchable metadata, while this service fetches the fresh movie details from TMDB.

This file handles:

- Fetching movie metadata from TMDB.
- Normalizing TMDB responses.
- Sample fallback movie data.

Look here if movie cards need more fields, such as runtime, cast, director, backdrop image, language, or streaming providers.

## 6. Understand Environment Settings

File:

```text
feelnima-backend/src/config.py
```

This file maps `.env` values into typed backend settings.

Important values:

- `GEMINI_API_KEY`
- `TMDB_API_READ_ACCESS_TOKEN`
- `QDRANT_HOST`
- `QDRANT_API_KEY`
- `QDRANT_COLLECTION`
- `EMBEDDING_MODEL_ID`
- `EMBEDDING_DIMENSIONS`
- `LLM_MODEL_ID`

If the app behaves like it is in fallback mode, check this file and `.env`.

## 7. Understand Corpus Ingestion

File:

```text
feelnima-backend/scripts/ingest_tmdb.py
```

This script builds the searchable movie corpus.

It:

1. Downloads the daily TMDB export.
2. Streams the compressed JSON lines file.
3. Filters popular, non-adult movies.
4. Fetches detailed TMDB metadata and keywords.
5. Builds semantic text documents.
6. Generates Gemini embeddings.
7. Upserts vectors into Qdrant.

Go here when recommendation quality seems poor because the database content is missing, stale, or badly embedded.

## 8. Understand Scheduled Sync

File:

```text
feelnima-backend/.github/workflows/tmdb-sync.yml
```

This GitHub Action runs the ingestion pipeline weekly.

It expects secrets:

- `TMDB_API_READ_ACCESS_TOKEN`
- `QDRANT_HOST`
- `QDRANT_API_KEY`
- `GEMINI_API_KEY`

It also supports repository variables:

- `QDRANT_COLLECTION`
- `EMBEDDING_MODEL_ID`
- `EMBEDDING_DIMENSIONS`

Use this file when preparing production automation.

## 9. Understand The Frontend API Boundary

File:

```text
feelnima-frontend/src/utils/api.ts
```

This defines frontend TypeScript interfaces matching the backend schemas and contains `fetchRecommendations`.

If backend response fields change, update this file and the backend schemas together.

## 10. Understand Local Emotion Detection

File:

```text
feelnima-frontend/src/hooks/useEmotion.ts
```

This hook currently uses a privacy-preserving local lexicon fallback.

It returns:

```ts
{
  primary_emotion: string;
  intensity: number;
}
```

This is the future integration point for the real FeelNima browser model.

The original implementation plan suggested `@xenova/transformers`, but that package was removed because its dependency tree produced critical npm audit findings. A safer ONNX/WebGPU/WASM path still needs to be selected.

## 11. Understand The Search UI

File:

```text
feelnima-frontend/src/components/SearchInput.tsx
```

This component owns:

- Query input.
- Optional genre input.
- Submit button.

It does not call the backend directly. It passes the query up to the page container.

## 12. Understand Movie Rendering

File:

```text
feelnima-frontend/src/components/MovieGrid.tsx
```

This renders returned recommendations as movie cards.

It expects:

- `title`
- `poster_path`
- `tagline`
- `vote_average`
- `vibe_match_reason`

Go here to change how recommendations look.

## 13. Understand The Frontend Page Flow

File:

```text
feelnima-frontend/src/app/page.tsx
```

This is the frontend feature coordinator.

It:

1. Reads the user query from `SearchInput`.
2. Calls `useEmotion().analyzeText`.
3. Sends the query and emotion to the backend.
4. Stores the synthesized query and results.
5. Renders status text and `MovieGrid`.

If the UI flow feels wrong, start here.

## 14. Understand Frontend Backend Routing

File:

```text
feelnima-frontend/next.config.js
```

This config rewrites:

```text
/api/recommend
```

to:

```text
NEXT_PUBLIC_BACKEND_URL/api/recommend
```

By default, that points at:

```text
http://localhost:8000
```

If frontend requests fail, check this file and `feelnima-frontend/.env.local`.

## Current Implementation Status

Implemented:

- Backend request/response schemas.
- FastAPI recommendation endpoint.
- Gemini REST integration for text and embeddings.
- Qdrant service wrapper.
- TMDB hydration wrapper.
- TMDB ingestion script.
- Weekly GitHub Actions ingestion workflow.
- Next.js frontend shell.
- Local fallback emotion detector.
- Movie grid rendering.
- Local fallback mode for no credentials.

Still left:

- Add real production secrets.
- Run ingestion against live TMDB, Gemini, and Qdrant.
- Verify real Qdrant search quality.
- Replace lexicon emotion fallback with the actual FeelNima local model.
- Add automated tests.
- Add deployment configs for Vercel and the backend host.
- Improve recommendation ranking once real corpus data exists.
- Add richer TMDB metadata, such as backdrop, runtime, cast, director, and providers.

## Feature Change Map

Use this when you know what you want to change.

Change backend request or response fields:

```text
feelnima-backend/src/schemas.py
feelnima-frontend/src/utils/api.ts
```

Change recommendation orchestration:

```text
feelnima-backend/src/main.py
```

Change Gemini prompts or models:

```text
feelnima-backend/src/services/llm_service.py
feelnima-backend/.env.example
```

Change vector search behavior:

```text
feelnima-backend/src/services/vector_db.py
feelnima-backend/scripts/ingest_tmdb.py
```

Change movie metadata fields:

```text
feelnima-backend/src/services/tmdb_client.py
feelnima-backend/src/schemas.py
feelnima-frontend/src/components/MovieGrid.tsx
```

Change emotion detection:

```text
feelnima-frontend/src/hooks/useEmotion.ts
```

Change UI flow:

```text
feelnima-frontend/src/app/page.tsx
feelnima-frontend/src/components/SearchInput.tsx
feelnima-frontend/src/components/MovieGrid.tsx
```

Change local/prod frontend API target:

```text
feelnima-frontend/next.config.js
feelnima-frontend/.env.local
```

Change ingestion automation:

```text
feelnima-backend/scripts/ingest_tmdb.py
feelnima-backend/.github/workflows/tmdb-sync.yml
```
