"use client";

import { MovieRecommendation } from "@/utils/api";
import MovieCard from "./MovieCard";
import "./MovieGrid.css";

const EMOTIONS: Record<string, { label: string }> = {
  sadness: { label: "a little low" },
  melancholic: { label: "a little low" },
  joy: { label: "bright & buoyant" },
  hopeful: { label: "bright & buoyant" },
  anger: { label: "charged up" },
  angry: { label: "charged up" },
  fear: { label: "on edge" },
  disgust: { label: "over it" },
  surprise: { label: "curious" },
  neutral: { label: "open to anything" },
};

interface MovieGridProps {
  movies: MovieRecommendation[];
  emotion?: string;
  canRefresh?: boolean;
  onRefresh: () => void;
  onSelectMovie?: (movie: MovieRecommendation) => void;
}

export function MovieGrid({
  movies,
  emotion = "neutral",
  canRefresh = true,
  onRefresh,
  onSelectMovie,
}: MovieGridProps) {
  const mood = EMOTIONS[emotion] || EMOTIONS.neutral;

  return (
    <section className="results">
      <div className="results-heading">
        <div>
          <span className="section-kicker">YOUR CURATED FREQUENCY</span>
          <h2>
            Films for feeling <em>{mood.label}</em>
          </h2>
        </div>
        {canRefresh && (
          <button className="refresh-button glass" onClick={onRefresh}>
            Refresh the vibe
          </button>
        )}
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
