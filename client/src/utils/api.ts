import { LOCAL_MOVIE_DATABASE, LocalMovie } from "./localMovieCorpus";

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

export interface ApiStatus {
  gemini_available: boolean;
  is_rate_limited: boolean;
  rate_limited_until?: number | null;
  gemini_configured: boolean;
  qdrant_configured: boolean;
  tmdb_configured: boolean;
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

export async function checkApiStatus(): Promise<ApiStatus> {
  try {
    const response = await fetch("/api/status", { cache: "no-store" });
    if (!response.ok) {
      if (response.status === 429) {
        return {
          gemini_available: false,
          is_rate_limited: true,
          gemini_configured: true,
          qdrant_configured: true,
          tmdb_configured: true,
        };
      }
      return {
        gemini_available: false,
        is_rate_limited: false,
        gemini_configured: false,
        qdrant_configured: false,
        tmdb_configured: false,
      };
    }
    return await response.json();
  } catch {
    return {
      gemini_available: false,
      is_rate_limited: false,
      gemini_configured: false,
      qdrant_configured: false,
      tmdb_configured: false,
    };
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

const STOP_WORDS = new Set([
  "the", "and", "for", "are", "but", "not", "you", "all", "can", "had", "her", "was",
  "one", "our", "out", "day", "get", "has", "him", "his", "how", "its", "may", "new",
  "now", "old", "see", "way", "who", "did", "let", "say", "she", "too", "use", "with",
  "feel", "feeling", "want", "need", "like", "just", "very", "really", "movie", "film",
]);

function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .split(/\W+/)
    .filter((word) => word.length >= 3 && !STOP_WORDS.has(word));
}

function scoreMovie(
  movie: LocalMovie,
  emotion: string,
  intensity: number,
  queryWords: string[],
  genreFilter?: string,
): number {
  let score = 0;

  if (movie.target_emotions.includes(emotion)) {
    score += 30 * intensity;
  } else if (emotion === "neutral") {
    score += 8;
  } else {
    score -= 4;
  }

  const searchable = [
    movie.title,
    movie.overview,
    movie.tagline,
    movie.genres.join(" "),
    movie.keywords.join(" "),
  ]
    .join(" ")
    .toLowerCase();

  for (const word of queryWords) {
    if (movie.title.toLowerCase().includes(word)) score += 18;
    if (movie.keywords.some((k) => k.includes(word) || word.includes(k))) score += 14;
    if (searchable.includes(word)) score += 8;
  }

  if (genreFilter) {
    const matchesGenre = movie.genres.some((g) => g.toLowerCase().includes(genreFilter));
    score += matchesGenre ? 22 : -6;
  }

  score += (movie.vote_average || 0) * 1.2;

  return score;
}

export async function fetchNormalModeRecommendations(input: {
  query: string;
  emotion_signal: EmotionSignal;
  target_genre?: string;
}): Promise<RecommendationResponse> {
  await new Promise((resolve) => setTimeout(resolve, 150));

  const emotion = input.emotion_signal.primary_emotion || "neutral";
  const intensity = input.emotion_signal.intensity ?? 0.5;
  const genreFilter = input.target_genre?.toLowerCase();
  const queryWords = tokenize(input.query);

  const scored = LOCAL_MOVIE_DATABASE.map((movie) => ({
    movie,
    score: scoreMovie(movie, emotion, intensity, queryWords, genreFilter),
  }));

  scored.sort((a, b) => b.score - a.score);

  const topScore = scored[0]?.score ?? 0;
  const minScore = Math.max(topScore - 18, topScore * 0.55);
  const topResults = scored
    .filter((entry) => entry.score >= minScore)
    .slice(0, 6)
    .map(({ movie }) => {
      const { target_emotions: _emotions, keywords: _keywords, ...result } = movie;
      return result;
    });

  return {
    synthesized_query: "",
    detected_emotion: input.emotion_signal,
    results: topResults,
  };
}

