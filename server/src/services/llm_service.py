import asyncio

import httpx

from src.config import Settings
from src.schemas import EmotionSignal


class LLMService:
    def __init__(self, settings: Settings):
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is required")
        self.settings = settings
        self.base_url = "https://generativelanguage.googleapis.com/v1beta"
        self._client = httpx.AsyncClient(timeout=30.0, headers=self._headers())

    async def aclose(self) -> None:
        await self._client.aclose()
    # Transforms the user's query to a well defined prompt for vectordb search
    async def synthesize_search_query(self, query: str, emotion: EmotionSignal) -> str:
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
    # Helper function to embed texts
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        tasks = [self._embed_text(text) for text in texts]
        return await self._gather_limited(tasks, limit=10)
    # Helper Function to explain why it chose this
    async def build_vibe_reason(
        self,
        user_query: str,
        emotion: EmotionSignal,
        movie_title: str,
        overview: str,
    ) -> str:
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
    # Utility function to generate text using the LLM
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
                "contents": [{"role": "user", "parts": [{"text": input_text}]}],
                "systemInstruction": {"parts": [{"text": system_instruction}]},
                "generationConfig": {
                    "temperature": temperature,
                    "maxOutputTokens": max_output_tokens,
                },
            },
        )
        return self._extract_interaction_text(response)
    # Utility function to embed query
    async def _embed_text(self, text: str) -> list[float]:
        model = self.settings.embedding_model_id
        response = await self._post_json(
            f"/models/{model}:embedContent",
            {
                "content": {"parts": [{"text": text}]},
                "embedContentConfig": {
                    "taskType": "RETRIEVAL_DOCUMENT",
                    "outputDimensionality": self.settings.embedding_dimensions,
                },
            },
        )
        embedding = response.get("embedding") or (response.get("embeddings") or [{}])[0]
        values = embedding.get("values")
        if not values:
            raise RuntimeError("Gemini embedding response did not include values")
        return values
    # Utility function return json response
    async def _post_json(self, path: str, payload: dict) -> dict:
        response = await self._client.post(f"{self.base_url}{path}", json=payload)
        response.raise_for_status()
        return response.json()
    # Utility function to return headers
    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": self.settings.gemini_api_key,
        }
    # Function to run tasks while not getting rate limited and return only a set number of results
    @staticmethod
    async def _gather_limited(tasks, limit: int):
        semaphore = asyncio.Semaphore(limit)

        async def run(task):
            async with semaphore:
                return await task

        return await asyncio.gather(*(run(task) for task in tasks))

    @staticmethod
    def _extract_interaction_text(data: dict) -> str:
        candidates = data.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            text = " ".join(part.get("text", "") for part in parts).strip()
            if text:
                return text
        raise RuntimeError("Gemini text response did not include text")
