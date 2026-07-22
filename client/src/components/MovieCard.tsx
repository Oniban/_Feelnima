"use client";

import { MovieRecommendation } from "@/utils/api";
import "./MovieCard.css";

interface MovieCardProps {
  movie: MovieRecommendation;
  index: number;
  onSelect?: (movie: MovieRecommendation) => void;
}

export function MovieCard({ movie, index, onSelect }: MovieCardProps) {
  const posterUrl = movie.poster_path
    ? movie.poster_path.startsWith("http")
      ? movie.poster_path
      : `https://image.tmdb.org/t/p/w500${movie.poster_path}`
    : "https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?auto=format&fit=crop&w=500&q=80";

  const releaseYear = movie.release_date
    ? new Date(movie.release_date).getFullYear()
    : "";

  const imdbUrl = movie.imdb_id
    ? `https://www.imdb.com/title/${movie.imdb_id}/`
    : `https://www.imdb.com/find?q=${encodeURIComponent(movie.title)}`;
  const netflixUrl = `https://www.netflix.com/search?q=${encodeURIComponent(movie.title)}`;
  const ratingText = movie.vote_average ? movie.vote_average.toFixed(1) : "7.5";

  const handleCardClick = (e: React.MouseEvent) => {
    // If user clicked directly on link, let link action happen or handle modal
    if (onSelect) {
      onSelect(movie);
    }
  };

  return (
    <article
      className="movie-card glass"
      style={{ "--delay": `${index * 70}ms` } as React.CSSProperties}
      onClick={handleCardClick}
    >
      <div className="poster-link cursor-pointer">
        <img className="movie-poster" src={posterUrl} alt={movie.title} loading="lazy" />
        <div className="poster-sheen" />
        <span className="rating">{ratingText}</span>
        <span className="open-cue">
          Watch Options
        </span>
      </div>

      <div className="movie-info">
        <div className="movie-topline">
          <span>{releaseYear}</span>
          <span>{movie.genres?.slice(0, 2).join(" · ") || "Film"}</span>
        </div>
        <h3>
          <a
            href={imdbUrl}
            target="_blank"
            rel="noreferrer"
            onClick={(e) => {
              e.stopPropagation();
              if (onSelect) {
                e.preventDefault();
                onSelect(movie);
              }
            }}
          >
            {movie.title}
          </a>
        </h3>
        <p>{movie.vibe_match_reason || movie.overview}</p>
        <div className="movie-actions">
          <a
            className="imdb-link"
            href={imdbUrl}
            target="_blank"
            rel="noreferrer"
            onClick={(e) => {
              e.stopPropagation();
              if (onSelect) {
                e.preventDefault();
                onSelect(movie);
              }
            }}
          >
            IMDb
          </a>
          <a
            className="netflix-link"
            href={netflixUrl}
            target="_blank"
            rel="noreferrer"
            onClick={(e) => {
              e.stopPropagation();
              if (onSelect) {
                e.preventDefault();
                onSelect(movie);
              }
            }}
          >
            <b>N</b> Find on Netflix
          </a>
        </div>
      </div>
    </article>
  );
}

export default MovieCard;
