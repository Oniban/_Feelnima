# Pydantic models for the recommendation API request/response
from typing import Annotated, Literal, Optional
from pydantic import BaseModel, Field, StringConstraints

class EmotionSignal(BaseModel):
    primary_emotion: str = Field(..., max_length=30, examples=["melancholic"])
    intensity: float = Field(..., ge=0.0, le=1.0, examples=[0.85])

class RecommendationRequest(BaseModel):
    # Bounded so one request can't send an arbitrarily large prompt to Gemini;
    # 1200 matches the client textarea's maxLength.
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)] = Field(
        ..., examples=["I want a slow, rainy mystery"]
    )
    emotion_signal: Optional[EmotionSignal] = None
    target_genre: Optional[Annotated[str, StringConstraints(max_length=40)]] = None

class MovieRecommendation(BaseModel):
    tmdb_id: int
    title: str
    overview: str = ""
    genres: list[str] = []
    poster_path: str | None = None
    tagline: str = ""
    vote_average: float | None = None
    release_date: str = ""
    vibe_match_reason: str | None = None
    imdb_id: str | None = None

class RecommendationResponse(BaseModel):
    synthesized_query: str
    detected_emotion: EmotionSignal
    results: list[MovieRecommendation]

class ErrorResponse(BaseModel):
    error: str
    request_id: str
    invalid_fields: Optional[list[str]] = None


class FeedbackRequest(BaseModel):
    tmdb_id: int = Field(..., gt=0)
    emotion: str = Field(..., pattern=r"^[a-z_]{1,30}$", examples=["melancholic"])
    vote: Literal[1, -1]
