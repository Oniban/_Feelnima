export interface EmotionSignal {
  primary_emotion: string;
  intensity: number;
}

export interface MovieRecommendation {
  tmdb_id: number;
  title: string;
  overview: string;
  genres: string[];
  poster_path?: string | null;
  tagline: string;
  vote_average?: number | null;
  release_date: string;
  vibe_match_reason?: string | null;
  imdb_id?: string | null;
}

export interface RecommendationResponse {
  synthesized_query: string;
  detected_emotion: EmotionSignal;
  results: MovieRecommendation[];
}

export class ApiError extends Error {
  status: number;
  isRateLimit: boolean;
  retryAfter?: number;

  constructor(message: string, status: number, isRateLimit = false, retryAfter?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.isRateLimit = isRateLimit;
    this.retryAfter = retryAfter;
  }
}

export async function fetchRecommendations(input: {
  query: string;
  emotion_signal: EmotionSignal;
  target_genre?: string;
}) {
  const response = await fetch("/api/recommend", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });

  if (!response.ok) {
    let errorText = "Recommendation request failed";
    try {
      const data = await response.json();
      if (data && data.error) {
        errorText = data.error;
      }
    } catch {
      errorText = await response.text();
    }

    const retryHeader = response.headers.get("retry-after");
    const retryAfter = retryHeader ? parseInt(retryHeader, 10) : undefined;
    const lowerMsg = errorText.toLowerCase();

    const isRateLimit =
      response.status === 429 ||
      lowerMsg.includes("rate limit") ||
      lowerMsg.includes("too quickly") ||
      lowerMsg.includes("quota") ||
      lowerMsg.includes("gemini");

    throw new ApiError(errorText || "Recommendation request failed", response.status, isRateLimit, retryAfter);
  }

  return response.json() as Promise<RecommendationResponse>;
}

