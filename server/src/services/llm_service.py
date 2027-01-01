import asyncio
import json
import random
import time
from typing import Optional

import httpx

from src.cache import CacheBackend
from src.config import Settings
from src.exceptions import UpstreamServiceError
from src.logging_config import get_logger
from src.schemas import EmotionSignal

logger = get_logger(__name__)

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

_VIBE_REASONS_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "reasons": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tmdb_id": {"type": "integer"},
                    "reason": {"type": "string"},
                },
                "required": ["tmdb_id", "reason"],
            },
            "description": "One entry per candidate movie, each with a one-sentence "
            "explanation of why it fits the user's query and mood.",
        }
    },
    "required": ["reasons"],
}

_RETRYABLE_STATUS_CODES = {408, 425, 429, 500, 502, 503, 504}

class LLMService:
    def __init__(self, settings: Settings, cache_backend: Optional[CacheBackend] = None):
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is required")
        self.settings = settings
        self.cache_backend = cache_backend
        self.base_url = "https://generativelanguage.googleapis.com/v1beta"
        self._client = httpx.AsyncClient(timeout=30.0, headers=self._headers())

        self._generate_semaphore = asyncio.Semaphore(settings.gemini_max_concurrency)

    async def aclose(self) -> None:
        await self._client.aclose()

    # Transforms the user's query to a well defined prompt for vectordb search
    async def synthesize_search_query(self, query: str, emotion: EmotionSignal) -> str:
        try:
            return await self._generate_text(
                system_instruction=(
                    "You are an expert cinematic prompt engineer. Transform raw movie "
                    "requests and detected emotional state into one concise sentence for "
                    "vector search. Output only the search string. "
                    "Do not use emojis or decorative symbols in your output."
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

    # LLM reranking
    async def rerank(self, query: str, emotion: EmotionSignal, candidates: list[dict]) -> list[int]:
        original_order = [c["tmdb_id"] for c in candidates]
        if len(candidates) <= 1:
            return original_order

        listing = "\n".join(
            f"- tmdb_id={c['tmdb_id']}: \"{c['title']}\" "
            f"({', '.join(c.get('genres') or [])}) — {c.get('overview', '')[:280]}"
            for c in candidates
        )
        try:
            raw = await self._generate_text(
                system_instruction=(
                    "You are a film curator re-ranking vector-search results. Given the "
                    "user's query, their emotional state, and a list of candidate movies, "
                    "reorder the candidates from most to least relevant to what the user "
                    "actually wants right now. Prioritize explicit genre and format requests "
                    "over incidental details such as weather or setting. Every candidate id "
                    "must appear exactly once in your answer — do not add, drop, or invent ids. "
                    "Do not use emojis or decorative symbols in your output."
                ),
                input_text=(
                    f'USER QUERY: "{query}"\n'
                    f"USER MOOD: {emotion.primary_emotion} (intensity {emotion.intensity:.2f})\n"
                    f"CANDIDATES:\n{listing}"
                ),
                temperature=0.2,
                max_output_tokens=600,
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

    # Stage 6: contextual justification — ONE call covering every candidate
    # (not one call per movie). This is the main lever against free-tier RPM
    # limits: with up to 6 candidates, the old per-movie version alone could
    # burn 6 Gemini requests in a single /api/recommend call. Mirrors the
    # rerank() pattern: structured JSON output, one entry per tmdb_id.
    async def build_vibe_reasons(
        self,
        user_query: str,
        emotion: EmotionSignal,
        movies: list[dict],
    ) -> dict[int, str]:
        if not movies:
            return {}
        listing = "\n".join(
            f"- tmdb_id={m['tmdb_id']}: \"{m['title']}\" — {m.get('overview', '')[:280]}"
            for m in movies
        )
        try:
            raw = await self._generate_text(
                system_instruction=(
                    "You are an analytical movie concierge. For EACH movie listed, write "
                    "one direct, empathetic sentence explaining why it fits the user's "
                    "query and mood. Return exactly one entry per tmdb_id given — do not "
                    "add, drop, or invent ids. "
                    "Do not use emojis or decorative symbols in your output."
                ),
                input_text=(
                    f'USER QUERY: "{user_query}"\n'
                    f"USER MOOD: {emotion.primary_emotion}\n"
                    f"CANDIDATES:\n{listing}"
                ),
                temperature=0.5,
                max_output_tokens=80 * len(movies),
                response_schema=_VIBE_REASONS_RESPONSE_SCHEMA,
            )
            data = _parse_json_response(raw)
            return {int(item["tmdb_id"]): item["reason"] for item in data["reasons"]}
        except Exception:
            logger.warning("Batched vibe reason generation failed; omitting explanations", exc_info=True)
            return {}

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
        # Flash-Lite 3.5 accepts a thinking level. The older budget field returns 400.
        thinking = {"thinkingLevel": "MINIMAL"} if model.startswith("gemini-3.5-flash-lite") else {"thinkingBudget": 0}
        generation_config: dict = {
            "temperature": temperature,
            "maxOutputTokens": max_output_tokens,
            "thinkingConfig": thinking,
        }
        if response_schema is not None:
            generation_config["responseMimeType"] = "application/json"
            generation_config["responseSchema"] = response_schema

        # Bound queueing and the entire retry loop, including slow response bodies.
        timeout = self.settings.gemini_timeout_seconds
        deadline = time.monotonic() + timeout
        async with asyncio.timeout(timeout):
            async with self._generate_semaphore:
                response = await self._post_json_with_retry(
                    f"/models/{model}:generateContent",
                    {
                        "contents": [{"role": "user", "parts": [{"text": input_text}]}],
                        "systemInstruction": {"parts": [{"text": system_instruction}]},
                        "generationConfig": generation_config,
                    },
                    deadline,
                )
        return self._extract_interaction_text(response)

    async def _post_json_with_retry(self, path: str, payload: dict, deadline: float, max_retries: int = 3) -> dict:
        delay = 0.5
        last_error: Optional[BaseException] = None
        last_status_code: Optional[int] = None
        last_retry_after: float = 60.0

        for attempt in range(max_retries + 1):
            try:
                response = await self._client.post(
                    f"{self.base_url}{path}", json=payload, timeout=max(0.1, deadline - time.monotonic())
                )
            except httpx.TransportError as exc:
                last_error = exc
                logger.warning(
                    "Gemini request transport error (attempt %d/%d) for %s: %r",
                    attempt + 1, max_retries + 1, path, exc,
                )
            else:
                if response.status_code < 400:
                    return response.json()
                last_status_code = response.status_code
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
                        parsed_delay = float(retry_after_header)
                        last_retry_after = parsed_delay
                        delay = max(delay, parsed_delay)
                    except ValueError:
                        pass
                logger.warning(
                    "Gemini request failed with retryable status %d (attempt %d/%d) for %s",
                    response.status_code, attempt + 1, max_retries + 1, path,
                )

            wait = delay + random.uniform(0, delay * 0.5)
            if attempt == max_retries or time.monotonic() + wait >= deadline:
                break
            await asyncio.sleep(wait)
            delay *= 2

        if last_status_code == 429 and self.cache_backend is not None:
            ttl = int(max(1.0, last_retry_after))
            logger.warning("Gemini 429 rate limit encountered; writing circuit breaker flag for %ds", ttl)
            await self.cache_backend.set("llm:gemini_rate_limited_until", str(time.time() + ttl), ttl)

        raise UpstreamServiceError(
            "Our AI service is temporarily unavailable. Please try again shortly.",
            log_message=f"Gemini request to {path} failed after {attempt + 1} attempt(s): {last_error!r}",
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
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    return json.loads(text)
