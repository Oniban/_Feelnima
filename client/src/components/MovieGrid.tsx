"use client";

import { MovieRecommendation } from "@/utils/api";
import MovieCard from "./MovieCard";
import "./MovieGrid.css";

const EMOTIONS: Record<string, { label: string; icon: string }> = {
  sadness: { label: "a little low", icon: "☂" },
  melancholic: { label: "a little low", icon: "☂" },
  joy: { label: "bright & buoyant", icon: "☀" },
  hopeful: { label: "bright & buoyant", icon: "☀" },
  anger: { label: "charged up", icon: "ϟ" },
  angry: { label: "charged up", icon: "ϟ" },
  fear: { label: "on edge", icon: "◌" },
  disgust: { label: "over it", icon: "〰" },
  surprise: { label: "curious", icon: "✦" },
  neutral: { label: "open to anything", icon: "○" },
};

const GOAL_COPY: Record<string, string> = {
  lift: "to gently move the needle upward",
  match: "to meet you exactly where you are",
  escape: "to take you somewhere completely different",
};

interface MovieGridProps {
  movies: MovieRecommendation[];
  emotion?: string;
  goal?: string;
  synthesizedQuery?: string;
  loading?: boolean;
  onRefresh: () => void;
  onSelectMovie?: (movie: MovieRecommendation) => void;
}

export function MovieGrid({
  movies,
  emotion = "neutral",
  goal = "lift",
  synthesizedQuery,
  loading = false,
  onRefresh,
  onSelectMovie,
}: MovieGridProps) {
  const mood = EMOTIONS[emotion] || EMOTIONS.neutral;
  const goalText = GOAL_COPY[goal] || GOAL_COPY.lift;

  const sampleGenres = Array.from(
    new Set(movies.flatMap((m) => m.genres || []))
  ).slice(0, 3);

  return (
    <section className={`results ${loading ? "is-refreshing" : ""}`}>
      <div className="results-heading">
        <div>
          <span className="section-kicker">YOUR CURATED FREQUENCY</span>
          <h2>
            Films for feeling <em>{mood.label}</em> <span>{mood.icon}</span>
          </h2>
          <p>
            {synthesizedQuery
              ? synthesizedQuery
              : sampleGenres.length
              ? `Tuned toward ${sampleGenres.join(", ")} ${goalText}.`
              : `Tuned ${goalText}.`}
          </p>
        </div>
        <button className="refresh-button glass" onClick={onRefresh} disabled={loading}>
          <span className={loading ? "spin" : ""}>↻</span>
          {loading ? "Retuning…" : "Refresh the vibe"}
        </button>
      </div>

      <div className="movie-grid">
        {movies.map((movie, index) => (
          <MovieCard
            key={movie.tmdb_id || index}
            movie={movie}
            index={index}
            onSelect={onSelectMovie}
          />
        ))}
      </div>
    </section>
  );
}

export default MovieGrid;
