import asyncio
import hashlib
import math

import httpx

from src.config import Settings
from src.schemas import EmotionSignal


class LLMService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.base_url = "https://generativelanguage.googleapis.com/v1beta"

    async def synthesize_search_query(self, query: str, emotion: EmotionSignal) -> str:
        fallback_query = (
            f"{query}. A {emotion.primary_emotion} cinematic mood with intensity "
            f"{emotion.intensity:.2f}, emphasizing atmosphere, pacing, visual tone, "
            "character psychology, and thematic texture."
        )
        if not self.settings.gemini_api_key:
            return fallback_query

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
        except Exception as e:
            print(f"Gemini synthesize_search_query failed: {e}. Falling back.")
            return fallback_query

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        fallback_embeddings = [self._fallback_embedding(text, self.settings.embedding_dimensions) for text in texts]
        if not self.settings.gemini_api_key:
            return fallback_embeddings

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                tasks = [self._embed_text(client, text) for text in texts]
                return await self._gather_limited(tasks, limit=10)
        except Exception as e:
            print(f"Gemini embed_texts failed: {e}. Falling back.")
            return fallback_embeddings

    async def build_vibe_reason(
        self,
        user_query: str,
        emotion: EmotionSignal,
        movie_title: str,
        overview: str,
    ) -> str:
        fallback_reason = (
            f"Because you asked for {user_query.lower()} while feeling "
            f"{emotion.primary_emotion}, {movie_title} is a strong fit for its mood, "
            "pace, and emotional texture."
        )
        if not self.settings.gemini_api_key:
            return fallback_reason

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
        except Exception as e:
            print(f"Gemini build_vibe_reason failed: {e}. Falling back.")
            return fallback_reason

    async def _generate_text(
        self,
        system_instruction: str,
        input_text: str,
        temperature: float,
        max_output_tokens: int,
    ) -> str:
        model = self.settings.llm_model_id
        response = await self._post_json(
            f"/models/{model}:generateContent",
            {
                "contents": [
                    {"role": "user", "parts": [{"text": input_text}]}
                ],
                "systemInstruction": {
                    "parts": [{"text": system_instruction}]
                },
                "generationConfig": {
                    "temperature": temperature,
                    "maxOutputTokens": max_output_tokens,
                },
            },
        )
        return self._extract_interaction_text(response)

    async def _embed_text(self, client: httpx.AsyncClient, text: str) -> list[float]:
        model = self.settings.embedding_model_id
        content = f"task: search result | query: {text}" if model == "gemini-embedding-2" else text
        response = await client.post(
            f"{self.base_url}/models/{model}:embedContent",
            headers=self._headers(),
            json={
                "content": {"parts": [{"text": content}]},
                "output_dimensionality": self.settings.embedding_dimensions,
            },
        )
        response.raise_for_status()
        data = response.json()
        embedding = data.get("embedding") or (data.get("embeddings") or [{}])[0]
        values = embedding.get("values")
        if not values:
            raise RuntimeError("Gemini embedding response did not include values")
        return values

    async def _post_json(self, path: str, payload: dict) -> dict:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(f"{self.base_url}{path}", headers=self._headers(), json=payload)
            response.raise_for_status()
            return response.json()

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": self.settings.gemini_api_key,
        }

    @staticmethod
    async def _gather_limited(tasks, limit: int):
        semaphore = asyncio.Semaphore(limit)

        async def run(task):
            async with semaphore:
                return await task

        return await asyncio.gather(*(run(task) for task in tasks))

    @staticmethod
    def _extract_interaction_text(data: dict) -> str:
        if data.get("output_text"):
            return str(data["output_text"]).strip()

        for step in reversed(data.get("steps", [])):
            content = step.get("content", [])
            if isinstance(content, str):
                return content.strip()
            for item in content:
                if isinstance(item, dict) and item.get("text"):
                    return str(item["text"]).strip()

        candidates = data.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            text = " ".join(part.get("text", "") for part in parts).strip()
            if text:
                return text

        raise RuntimeError("Gemini text response did not include text")

    @staticmethod
    def _fallback_embedding(text: str, dimensions: int) -> list[float]:
        vector = [0.0] * dimensions
        for token in text.lower().split():
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[idx] += sign
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]
