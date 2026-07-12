import asyncio

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from src.config import get_settings
from src.schemas import MovieRecommendation, RecommendationRequest, RecommendationResponse
from src.services.llm_service import LLMService
from src.services.tmdb_client import TMDBClient
from src.services.vector_db import VectorDB


settings = get_settings()
app = FastAPI(title="FeelNima RAG Recommendation API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

llm_service = LLMService(settings)
vector_db = VectorDB(settings)
tmdb_client = TMDBClient(settings)


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "environment": settings.fastapi_env,
        "qdrant_configured": bool(settings.qdrant_host and settings.qdrant_api_key),
        "tmdb_configured": bool(settings.tmdb_api_read_access_token),
        "gemini_configured": bool(settings.gemini_api_key),
    }

# The Main API Call
@app.post("/api/recommend", response_model=RecommendationResponse)
async def recommend(request: RecommendationRequest) -> RecommendationResponse:
    synthesized_query = await llm_service.synthesize_search_query(request.query, request.emotion_signal)
    query_vector = (await llm_service.embed_texts([synthesized_query]))[0]
    matches = await vector_db.search(query_vector, request.target_genre, limit=6)

    # Gathering all the semantically matched movies wrt query
    tmdb_ids = [int(match["payload"].get("tmdb_id") or match["payload"].get("id") or 0) for match in matches]
    tmdb_ids = [movie_id for movie_id in tmdb_ids if movie_id]
    if not tmdb_ids:
        raise HTTPException(status_code=404, detail="No matching movies found")
    # Hydrating the data from TMDB
    hydrated = await asyncio.gather(
        *(tmdb_client.fetch_movie(movie_id) for movie_id in tmdb_ids),
        return_exceptions=True,
    )

    movies: list[MovieRecommendation] = []
    for raw in hydrated:
        if not isinstance(raw, dict):
            continue
        movie = tmdb_client.normalize_movie(raw) # Converts the api result to a normal dict
        reason = await llm_service.build_vibe_reason(
            request.query,
            request.emotion_signal,
            movie["title"],
            movie["overview"],
        )
        movies.append(MovieRecommendation(**movie, vibe_match_reason=reason))

    return RecommendationResponse(synthesized_query=synthesized_query, results=movies)
