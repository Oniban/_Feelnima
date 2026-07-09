from typing import Optional

from pydantic import BaseModel, Field


class EmotionSignal(BaseModel):
    primary_emotion: str = Field(..., examples=["melancholic"])
    intensity: float = Field(..., ge=0.0, le=1.0, examples=[0.85])


class RecommendationRequest(BaseModel):
    query: str = Field(..., min_length=2, examples=["I want a slow, rainy mystery"])
    emotion_signal: EmotionSignal
    target_genre: Optional[str] = None


class MovieRecommendation(BaseModel):
    tmdb_id: int
    title: str
    overview: str = ""
    genres: list[str] = []
    poster_path: str | None = None
    tagline: str = ""
    vote_average: float | None = None
    release_date: str = ""
    vibe_match_reason: str


class RecommendationResponse(BaseModel):
    synthesized_query: str
    results: list[MovieRecommendation]
