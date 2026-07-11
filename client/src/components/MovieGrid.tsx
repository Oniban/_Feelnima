import { MovieRecommendation } from "@/utils/api";
import { Calendar, Star } from "lucide-react";

export function MovieGrid({ movies }: { movies: MovieRecommendation[] }) {
  if (!movies.length) {
    return (
      <section className="empty-state" aria-label="No recommendations yet">
        <div className="empty-frame">
          <span />
          <span />
          <span />
        </div>
        <div>
          <h3>Your recommendations will appear here.</h3>
          <p>Try a feeling, setting, tempo, or genre. The more specific the mood, the better the match.</p>
        </div>
      </section>
    );
  }

  return (
    <section className="movie-grid" aria-label="Recommended movies">
      {movies.map((movie) => (
        <article key={movie.tmdb_id} className="movie-card">
          <div className="poster-wrap">
            {movie.poster_path ? (
              <img
                src={`https://image.tmdb.org/t/p/w500${movie.poster_path}`}
                alt={movie.title}
                loading="lazy"
              />
            ) : (
              <div className="poster-fallback">{movie.title}</div>
            )}
            {movie.vote_average ? (
              <span className="rating-chip">
                <Star size={14} aria-hidden />
                {movie.vote_average.toFixed(1)}
              </span>
            ) : null}
          </div>
          <div className="movie-body">
            <div className="movie-meta">
              <h2>{movie.title}</h2>
              {movie.release_date ? (
                <span>
                  <Calendar size={14} aria-hidden />
                  {new Date(movie.release_date).getFullYear()}
                </span>
              ) : null}
            </div>
            {movie.genres?.length ? (
              <div className="genre-row">
                {movie.genres.slice(0, 3).map((genre) => (
                  <span key={genre}>{genre}</span>
                ))}
              </div>
            ) : null}
            {movie.tagline ? <p className="tagline">{movie.tagline}</p> : null}
            <p className="reason">{movie.vibe_match_reason}</p>
          </div>
        </article>
      ))}
    </section>
  );
}
