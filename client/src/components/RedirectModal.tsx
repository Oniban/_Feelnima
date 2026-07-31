"use client";

import React, { useEffect } from "react";
import { MovieRecommendation } from "@/utils/api";
import { X, ExternalLink, Star, Calendar, Film, PlayCircle, Sparkles } from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";

interface RedirectModalProps {
  movie: MovieRecommendation | null;
  onClose: () => void;
  mode?: "normal" | "rag";
}

export function RedirectModal({ movie, onClose, mode = "rag" }: RedirectModalProps) {
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    if (movie) {
      document.body.style.overflow = "hidden";
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => {
      document.body.style.overflow = "auto";
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [movie, onClose]);

  if (!movie) return null;

  const posterUrl = movie.poster_path
    ? movie.poster_path.startsWith("http")
      ? movie.poster_path
      : `https://image.tmdb.org/t/p/w500${movie.poster_path}`
    : null;

  const handleNetflixRedirect = () => {
    const netflixUrl = `https://www.netflix.com/search?q=${encodeURIComponent(movie.title)}`;
    window.open(netflixUrl, "_blank", "noopener,noreferrer");
  };

  const handleImdbRedirect = () => {
    const imdbUrl = movie.imdb_id
      ? `https://www.imdb.com/title/${movie.imdb_id}/`
      : `https://www.imdb.com/find?q=${encodeURIComponent(movie.title)}`;
    window.open(imdbUrl, "_blank", "noopener,noreferrer");
  };

  const releaseYear = movie.release_date
    ? new Date(movie.release_date).getFullYear()
    : null;

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 overflow-y-auto font-mono">
        {/* Backdrop */}
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          onClick={onClose}
          className="fixed inset-0 bg-black/85 backdrop-blur-md transition-opacity"
        />

        {/* Modal Window */}
        <motion.div
          initial={{ opacity: 0, scale: 0.94, y: 15 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.94, y: 15 }}
          transition={{ type: "spring", damping: 25, stiffness: 300 }}
          className="relative z-10 w-full max-w-2xl overflow-hidden bg-black border border-white/30 shadow-2xl text-white p-6 sm:p-8"
        >
          {/* Corner Frame Accents */}
          <div className="absolute top-0 left-0 w-4 h-4 border-t-2 border-l-2 border-cyan-400"></div>
          <div className="absolute top-0 right-0 w-4 h-4 border-t-2 border-r-2 border-cyan-400"></div>
          <div className="absolute bottom-0 left-0 w-4 h-4 border-b-2 border-l-2 border-cyan-400"></div>
          <div className="absolute bottom-0 right-0 w-4 h-4 border-b-2 border-r-2 border-cyan-400"></div>

          {/* Top Tech Header Bar */}
          <div className="flex items-center justify-between border-b border-white/20 pb-3 mb-6">
            <div className="text-xs text-white/70 font-bold tracking-widest uppercase">
              MOVIE DETAILS
            </div>
            <button
              onClick={onClose}
              className="p-1 text-white/60 hover:text-white border border-white/20 hover:border-white transition-colors"
            >
              <X size={18} />
            </button>
          </div>

          {/* Movie Details Header */}
          <div className="flex flex-col sm:flex-row gap-6 mb-6">
            {posterUrl && (
              <div className="w-32 h-48 flex-shrink-0 border border-white/20 overflow-hidden bg-white/5">
                <img
                  src={posterUrl}
                  alt={movie.title}
                  onError={(e) => {
                    (e.target as HTMLImageElement).src = "https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?auto=format&fit=crop&w=500&q=80";
                  }}
                  className="w-full h-full object-cover"
                />
              </div>
            )}
            <div className="flex-1">
              <div className="flex items-center gap-2 text-xs text-cyan-400 mb-2">
                <span>{movie.genres?.join(" · ") || "Film"}</span>
              </div>
              <h2 className="text-2xl sm:text-3xl font-bold tracking-wider mb-3 leading-tight">
                {movie.title}
              </h2>
              <div className="flex items-center gap-4 text-xs text-white/60 mb-4">
                {releaseYear && (
                  <span className="flex items-center gap-1">
                    <Calendar size={13} className="text-cyan-400" />
                    {releaseYear}
                  </span>
                )}
                {movie.vote_average && (
                  <span className="flex items-center gap-1 text-yellow-300 font-bold border border-white/20 px-2 py-0.5">
                    <Star size={13} className="fill-yellow-400 stroke-yellow-400" />
                    {movie.vote_average.toFixed(1)} / 10
                  </span>
                )}
              </div>
              {movie.tagline && (
                <p className="text-xs text-white/70 italic border-l-2 border-cyan-400 pl-3">
                  &quot;{movie.tagline}&quot;
                </p>
              )}
            </div>
          </div>

          {/* Vibe Match Reason */}
          {mode === "rag" && movie.vibe_match_reason && (
            <div className="bg-white/5 border border-cyan-400/40 p-4 mb-6 text-xs leading-relaxed">
              <div className="flex items-center gap-2 text-cyan-400 font-bold uppercase tracking-wider mb-1.5">
                <Sparkles size={14} />
                MATCH JUSTIFICATION
              </div>
              <p className="text-white/90 font-sans italic">{movie.vibe_match_reason}</p>
            </div>
          )}

          {/* Overview */}
          {movie.overview && (
            <div className="mb-6 text-xs text-white/70 leading-relaxed font-sans border-b border-white/10 pb-4">
              <h4 className="font-mono text-white/50 uppercase tracking-widest text-[10px] mb-1">SYNPOSIS</h4>
              <p className="line-clamp-3">{movie.overview}</p>
            </div>
          )}

          {/* Actions */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <button
              onClick={handleNetflixRedirect}
              className="flex items-center justify-center gap-2 py-3 px-4 bg-red-600/90 hover:bg-red-600 text-white font-bold text-xs border border-red-500 transition-all group"
            >
              <PlayCircle size={16} />
              <span>SEARCH ON NETFLIX</span>
              <ExternalLink size={12} className="opacity-70 group-hover:opacity-100 ml-auto" />
            </button>

            <button
              onClick={handleImdbRedirect}
              className="flex items-center justify-center gap-2 py-3 px-4 bg-yellow-500/90 hover:bg-yellow-500 text-black font-bold text-xs border border-yellow-400 transition-all group"
            >
              <Film size={16} />
              <span>VIEW ON IMDB</span>
              <ExternalLink size={12} className="opacity-70 group-hover:opacity-100 ml-auto" />
            </button>
          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  );
}

export default RedirectModal;
