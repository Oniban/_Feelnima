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
  vibe_match_reason: string;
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
    const message = await response.text();
    throw new Error(message || "Recommendation request failed");
  }

  return response.json() as Promise<{
    synthesized_query: string;
    results: MovieRecommendation[];
  }>;
}
