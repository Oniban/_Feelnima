import asyncio
import json
import random
from typing import Optional

import httpx

from src.cache import JSONCache, make_cache_key
from src.config import Settings
from src.exceptions import UpstreamServiceError
from src.logging_config import get_logger
from src.schemas import EmotionSignal

logger = get_logger(__name__)

_EMOTION_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "primary_emotion": {
            "type": "string",
            "description": "A single word or short phrase naming the dominant emotion "
            "expressed or sought in the query, e.g. 'melancholic', 'joyful', 'anxious', 'nostalgic'.",
        },
        "intensity": {
            "type": "number",
            "description": "How strongly the emotion is expressed, from 0.0 (barely present) to 1.0 (overwhelming).",
        },
    },
    "required": ["primary_emotion", "intensity"],
}

_RERANK_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "ordered_tmdb_ids": {
            "type": "array",
            "items": {"type": "integer"},
            "description": "The candidate tmdb_id values, reordered from most to least relevant "
            "to the user's query and emotional state. Must include every candidate id exactly once.",
        }
    },
    "required": ["ordered_tmdb_ids"],
}

_RETRYABLE_STATUS_CODES = {408, 425, 429, 500, 502, 503, 504}

class LLMService:
    """Gemini REST client: emotion, query synthesis, embeddings, rerank, vibe reasons."""

    def __init__(self, settings: Settings, cache: Optional[JSONCache] = None):
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is required")
        self.settings = settings
        self.cache = cache
        self.base_url = "https://generativelanguage.googleapis.com/v1beta"
        self._client = httpx.AsyncClient(timeout=30.0, headers=self._headers())

        self._embed_semaphore = asyncio.Semaphore(settings.gemini_max_concurrency)
        self._generate_semaphore = asyncio.Semaphore(settings.gemini_max_concurrency)

    async def aclose(self) -> None:
        await self._client.aclose()

    # Emotion Detection
    async def analyze_emotion(self, query: str) -> EmotionSignal:
        # Checks if the emotion as already been cached or not
        cache = self.cache
        cache_key = make_cache_key("emotion", self.settings.llm_model_id, query) if cache is not None else None
        if cache is not None and cache_key is not None:
            cached = await cache.get(cache_key)
            if cached:
                try:
                    return EmotionSignal(**cached)
                except Exception:
                    pass

        fallback = EmotionSignal(primary_emotion="neutral", intensity=0.5)
        try:
            raw = await self._generate_text(
                system_instruction=(
                    "You are an emotion-detection classifier for a movie recommendation system. "
                    "Read the user's request and identify the single dominant emotion they are "
                    "feeling or seeking, plus how intensely it is expressed. Respond only with "
                    "the requested JSON object."
                ),
                input_text=f'USER INPUT: "{query}"',
                temperature=0.2,
                max_output_tokens=60,
                response_schema=_EMOTION_RESPONSE_SCHEMA,
            )
            data = _parse_json_response(raw)
            intensity = max(0.0, min(1.0, float(data["intensity"])))
            signal = EmotionSignal(
                primary_emotion=str(data["primary_emotion"]).strip().lower(),
                intensity=intensity,
            )
        except Exception:
            logger.warning("Emotion detection failed for query=%r; falling back to neutral", query, exc_info=True)
            return fallback

        if cache is not None and cache_key is not None:
            await cache.set(cache_key, signal.model_dump(), self.settings.embedding_cache_ttl_seconds)
        return signal

    # Transforms the user's query to a well defined prompt for vectordb search
    async def synthesize_search_query(self, query: str, emotion: EmotionSignal) -> str:
        try:
            return await self._generate_text(
                system_instruction=(
                    "You are an expert cinematic prompt engineer. Transform raw movie "
                    "requests and detected emotional state into one dense paragraph for "
                    "vector search. Output only the search string."
                ),
                input_text=(
                    f'USER INPUT: "{query}"\n'
                    f"DETECTED MOOD: {emotion.primary_emotion} "
                    f"(Intensity: {emotion.intensity:.2f}/1.0)"
                ),
                temperature=0.4,
                max_output_tokens=140,
            )
        except Exception:
            logger.warning("Query synthesis failed for query=%r; falling back to raw query", query, exc_info=True)
            return f"{query} ({emotion.primary_emotion} mood)"

    # Embeddings
    async def embed_query(self, text: str) -> list[float]:
        cache = self.cache
        cache_key = (
            make_cache_key("embed", self.settings.embedding_model_id, "query", text) if cache is not None else None
        )
        if cache is not None and cache_key is not None:
            cached = await cache.get(cache_key)
            if cached is not None:
                return cached

        vector = await self._embed_text(text, task_type="RETRIEVAL_QUERY")

        if cache is not None and cache_key is not None:
            await cache.set(cache_key, vector, self.settings.embedding_cache_ttl_seconds)
        return vector

    # Helper function to embed many documents at once
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        async def _bounded(text: str) -> list[float]:
            async with self._embed_semaphore:
                return await self._embed_text(text, task_type="RETRIEVAL_DOCUMENT")

        return await asyncio.gather(*(_bounded(text) for text in texts))

    # LLM reranking
    async def rerank(self, query: str, emotion: EmotionSignal, candidates: list[dict]) -> list[int]:
        """Ask the LLM whether the vector-search order matches the user's
        intent/mood, and re-sort if not.

        `candidates` is a list of dicts with at least `tmdb_id`, `title`,
        `overview`. Returns a list of tmdb_ids in the (possibly reordered)
        final order.

        Never raises: if the call fails, times out, or returns a malformed/
        incomplete permutation, we fall back to the original vector-search
        order (the safe default) rather than failing the whole request.
        """
        original_order = [c["tmdb_id"] for c in candidates]
        if len(candidates) <= 1:
            return original_order

        listing = "\n".join(
            f"- tmdb_id={c['tmdb_id']}: \"{c['title']}\" — {c.get('overview', '')[:280]}"
            for c in candidates
        )
        try:
            raw = await self._generate_text(
                system_instruction=(
                    "You are a film curator re-ranking vector-search results. Given the "
                    "user's query, their emotional state, and a list of candidate movies, "
                    "reorder the candidates from most to least relevant to what the user "
                    "actually wants right now. Every candidate id must appear exactly once "
                    "in your answer — do not add, drop, or invent ids."
                ),
                input_text=(
                    f'USER QUERY: "{query}"\n'
                    f"USER MOOD: {emotion.primary_emotion} (intensity {emotion.intensity:.2f})\n"
                    f"CANDIDATES:\n{listing}"
                ),
                temperature=0.2,
                max_output_tokens=200,
                response_schema=_RERANK_RESPONSE_SCHEMA,

            )
            data = _parse_json_response(raw)
            reranked = [int(x) for x in data["ordered_tmdb_ids"]]
        except Exception:
            logger.warning("Reranking call failed; keeping original vector-search order", exc_info=True)
            return original_order

        if sorted(reranked) != sorted(original_order):
            logger.warning(
                "Reranker returned an invalid permutation (got=%s, expected=%s); "
                "keeping original vector-search order",
                reranked,
                original_order,
            )
            return original_order
        return reranked

    # Stage 6: contextual justification
    async def build_vibe_reason(
        self,
        user_query: str,
        emotion: EmotionSignal,
        movie_title: str,
        overview: str,
    ) -> str:
        """Never raises: a missing "why this movie" blurb shouldn't remove an
        otherwise-good recommendation from the response."""
        try:
            return await self._generate_text(
                system_instruction=(
                    "You are an analytical movie concierge. Write one direct, empathetic "
                    "sentence explaining why a movie fits the user's query and mood."
                ),
                input_text=(
                    f'USER QUERY: "{user_query}"\n'
                    f"USER MOOD: {emotion.primary_emotion}\n"
                    f"TARGET MOVIE DATA:\n- Title: {movie_title}\n- Overview: {overview}"
                ),
                temperature=0.5,
                max_output_tokens=80,
            )
        except Exception:
            logger.warning("Vibe reason generation failed for title=%r; using fallback text", movie_title, exc_info=True)
            return f"\"{movie_title}\" is a strong match for a {emotion.primary_emotion} mood tonight."

    # Low-level Gemini REST calls
    async def _generate_text(
        self,
        system_instruction: str,
        input_text: str,
        temperature: float,
        max_output_tokens: int,
        response_schema: Optional[dict] = None,
    ) -> str:
        model = self.settings.llm_model_id
        generation_config = {
            "temperature": temperature,
            "maxOutputTokens": max_output_tokens,
            "thinkingConfig": {"thinkingLevel": "minimal"},
        }
        if response_schema is not None:
            generation_config["responseMimeType"] = "application/json"
            generation_config["responseSchema"] = response_schema

        async with self._generate_semaphore:
            response = await self._post_json_with_retry(
                f"/models/{model}:generateContent",
                {
                    "contents": [{"role": "user", "parts": [{"text": input_text}]}],
                    "systemInstruction": {"parts": [{"text": system_instruction}]},
                    "generationConfig": generation_config,
                },
            )
        return self._extract_interaction_text(response)

    # Utility function to embed a single piece of text.
    async def _embed_text(self, text: str, task_type: str) -> list[float]:
        model = self.settings.embedding_model_id
        async with self._embed_semaphore:
            response = await self._post_json_with_retry(
                f"/models/{model}:embedContent",
                {
                    "content": {"parts": [{"text": text}]},
                    # NOTE: these are top-level fields on the embedContent
                    # request body per Gemini's REST API — NOT nested under
                    # an "embedContentConfig" wrapper. The original code
                    # nested them, which silently made Gemini ignore both
                    # taskType and outputDimensionality (it defaults to
                    # 3072-dim, unweighted-for-retrieval embeddings), which
                    # would have produced dimension-mismatch errors against
                    # Qdrant's configured vector size and worse retrieval
                    # quality even when dimensions happened to match.
                    "taskType": task_type,
                    "outputDimensionality": self.settings.embedding_dimensions,
                },
            )
        embedding = response.get("embedding") or (response.get("embeddings") or [{}])[0]
        values = embedding.get("values")
        if not values:
            raise UpstreamServiceError(
                "Search is temporarily unavailable. Please try again shortly.",
                log_message="Gemini embedding response did not include values",
            )
        return values

    async def _post_json_with_retry(self, path: str, payload: dict, max_retries: int = 3) -> dict:
        delay = 0.5
        last_error: Optional[BaseException] = None

        for attempt in range(max_retries + 1):
            try:
                response = await self._client.post(f"{self.base_url}{path}", json=payload)
            except httpx.TransportError as exc:
                last_error = exc
                logger.warning(
                    "Gemini request transport error (attempt %d/%d) for %s: %s",
                    attempt + 1, max_retries + 1, path, exc,
                )
            else:
                if response.status_code < 400:
                    return response.json()
                if response.status_code not in _RETRYABLE_STATUS_CODES:
                    # Non-retryable client error (bad request, bad API key, etc.)
                    # — fail immediately rather than burning retry budget.
                    logger.error(
                        "Gemini request failed with non-retryable status %d for %s: %s",
                        response.status_code, path, response.text[:500],
                    )
                    raise UpstreamServiceError(
                        "Our AI service rejected the request.",
                        log_message=f"Gemini {response.status_code} on {path}: {response.text[:500]}",
                    )
                last_error = httpx.HTTPStatusError(
                    f"{response.status_code} on {path}", request=response.request, response=response
                )
                retry_after_header = response.headers.get("retry-after")
                if retry_after_header:
                    try:
                        delay = max(delay, float(retry_after_header))
                    except ValueError:
                        pass
                logger.warning(
                    "Gemini request failed with retryable status %d (attempt %d/%d) for %s",
                    response.status_code, attempt + 1, max_retries + 1, path,
                )

            if attempt < max_retries:
                await asyncio.sleep(delay + random.uniform(0, delay * 0.5))
                delay *= 2

        raise UpstreamServiceError(
            "Our AI service is temporarily unavailable. Please try again shortly.",
            log_message=f"Gemini request to {path} failed after {max_retries + 1} attempts: {last_error}",
        )

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": self.settings.gemini_api_key,
        }

    @staticmethod
    def _extract_interaction_text(data: dict) -> str:
        candidates = data.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            text = " ".join(part.get("text", "") for part in parts).strip()
            if text:
                return text
        raise UpstreamServiceError(
            "Our AI service returned an empty response.",
            log_message=f"Gemini text response did not include text: {data}",
        )


def _parse_json_response(raw: str) -> dict:
    """Parse a structured-output response. Even with responseMimeType set to
    application/json, defensively strip markdown code fences in case a model
    ever wraps its output in ```json ... ``` (seen occasionally in the wild)."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    return json.loads(text)
