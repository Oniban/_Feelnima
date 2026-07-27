"use client";

import React from "react";
import { MovieRecommendation } from "@/utils/api";
import { Star, Play, ExternalLink, Film } from "lucide-react";

interface MovieCardProps {
  movie: MovieRecommendation;
  index: number;
  mode?: "normal" | "rag";
  onSelect?: (movie: MovieRecommendation) => void;
}

export function MovieCard({ movie, index, mode = "rag", onSelect }: MovieCardProps) {
  const posterUrl = movie.poster_path
    ? movie.poster_path.startsWith("http")
      ? movie.poster_path
      : `https://image.tmdb.org/t/p/w500${movie.poster_path}`
    : "https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?auto=format&fit=crop&w=500&q=80";

  const releaseYear = movie.release_date
    ? new Date(movie.release_date).getFullYear()
    : "N/A";

  const ratingText = movie.vote_average ? movie.vote_average.toFixed(1) : "8.0";

  const handleCardClick = () => {
    if (onSelect) {
      onSelect(movie);
    }
  };

  return (
    <article
      onClick={handleCardClick}
      className="group relative bg-black/80 border border-white/20 hover:border-white/60 transition-all duration-300 flex flex-col justify-between overflow-hidden cursor-pointer p-4 font-mono shadow-xl"
    >
      {/* Corner Frame Accents */}
      <span className="absolute top-0 left-0 w-3 h-3 border-t-2 border-l-2 border-white/40 group-hover:border-cyan-400 transition-colors"></span>
      <span className="absolute top-0 right-0 w-3 h-3 border-t-2 border-r-2 border-white/40 group-hover:border-cyan-400 transition-colors"></span>
      <span className="absolute bottom-0 left-0 w-3 h-3 border-b-2 border-l-2 border-white/40 group-hover:border-cyan-400 transition-colors"></span>
      <span className="absolute bottom-0 right-0 w-3 h-3 border-b-2 border-r-2 border-white/40 group-hover:border-cyan-400 transition-colors"></span>

      {/* Top Meta Line */}
      <div className="flex items-center justify-between text-[10px] text-white/60 mb-3 border-b border-white/10 pb-2">
        <div className="flex items-center gap-2">
          <span className="text-cyan-400 font-bold">#{String(index + 1).padStart(3, "0")}</span>
          <span className="text-white/40">//</span>
          <span>{releaseYear}</span>
        </div>
        <div className="flex items-center gap-1 bg-white/10 px-2 py-0.5 border border-white/20 text-yellow-300">
          <Star className="w-3 h-3 fill-yellow-400 stroke-yellow-400" />
          <span className="font-bold text-[11px]">{ratingText}</span>
        </div>
      </div>

      {/* Poster Image Container */}
      <div className="relative aspect-[2/3] w-full overflow-hidden bg-white/5 border border-white/10 mb-4 group-hover:border-white/40 transition-all">
        <img
          src={posterUrl}
          alt={movie.title}
          loading="lazy"
          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500 opacity-90 group-hover:opacity-100"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-black via-transparent to-transparent opacity-80" />
        
        {/* Play Overlay */}
        <div className="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity bg-black/50 backdrop-blur-[2px]">
          <div className="flex items-center gap-2 bg-white text-black px-4 py-2 text-xs font-bold tracking-wider">
            <Play className="w-4 h-4 fill-black" />
            <span>VIEW DETAILS</span>
          </div>
        </div>

        {/* Mode Tag */}
        <div className="absolute bottom-2 left-2 bg-black/90 border border-white/20 text-[9px] px-2 py-0.5 text-white/80 tracking-widest uppercase">
          {mode === "rag" ? "RAG MATCH" : "LOCAL MATCH"}
        </div>
      </div>

      {/* Title & Genres */}
      <div className="flex-1 flex flex-col justify-between">
        <div>
          <h3 className="text-base font-bold text-white mb-2 leading-snug group-hover:text-cyan-400 transition-colors tracking-wide line-clamp-1">
            {movie.title}
          </h3>

          {/* Genre Badges */}
          <div className="flex flex-wrap gap-1.5 mb-3">
            {movie.genres?.slice(0, 3).map((genre, i) => (
              <span
                key={i}
                className="text-[9px] text-white/70 bg-white/5 border border-white/15 px-2 py-0.5 tracking-wider"
              >
                {genre}
              </span>
            ))}
          </div>

          {/* Reason Box */}
          <div className="bg-white/5 border-l-2 border-cyan-400 p-2.5 mb-4 text-xs text-white/80 leading-relaxed font-sans italic">
            "{movie.vibe_match_reason || movie.overview || "High emotional alignment score based on user mood requirements."}"
          </div>
        </div>

        {/* Action Bar */}
        <button
          onClick={handleCardClick}
          className="w-full flex items-center justify-center gap-2 py-2 text-xs font-mono text-white bg-transparent border border-white/30 group-hover:bg-white group-hover:text-black transition-all duration-200"
        >
          <Film className="w-3.5 h-3.5" />
          <span>EXPLORE MOVIE</span>
          <ExternalLink className="w-3 h-3 opacity-60" />
        </button>
      </div>
    </article>
  );
}

export default MovieCard;
