"use client";

import React, { useEffect } from "react";
import { MovieRecommendation } from "@/utils/api";
import { X, ExternalLink, Star, Calendar, Film, PlayCircle, Sparkles } from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";

interface RedirectModalProps {
  movie: MovieRecommendation | null;
  onClose: () => void;
}

export function RedirectModal({ movie, onClose }: RedirectModalProps) {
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
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 overflow-y-auto">
        {/* Backdrop */}
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          onClick={onClose}
          className="fixed inset-0 bg-black/80 backdrop-blur-md transition-opacity"
        />

        {/* Modal Window */}
        <motion.div
          initial={{ opacity: 0, scale: 0.92, y: 20 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.92, y: 20 }}
          transition={{ type: "spring", damping: 25, stiffness: 300 }}
          className="relative z-10 w-full max-w-2xl overflow-hidden rounded-3xl border border-white/15 bg-[#0e121b]/95 shadow-2xl backdrop-blur-2xl text-slate-100"
        >
          {/* Header Banner Background */}
          <div className="relative h-48 sm:h-60 w-full overflow-hidden bg-slate-900">
            {posterUrl ? (
              <img
                src={posterUrl}
                alt={movie.title}
                className="h-full w-full object-cover object-center blur-sm scale-110 opacity-40"
              />
            ) : (
              <div className="h-full w-full bg-gradient-to-r from-purple-900 to-indigo-900 opacity-60" />
            )}
            <div className="absolute inset-0 bg-gradient-to-t from-[#0e121b] via-[#0e121b]/60 to-transparent" />

            {/* Close Button */}
            <button
              onClick={onClose}
              className="absolute top-4 right-4 z-20 flex h-10 w-10 items-center justify-center rounded-full bg-black/50 text-slate-300 hover:text-white hover:bg-black/80 backdrop-blur-md transition-all border border-white/10"
              aria-label="Close modal"
            >
              <X size={20} />
            </button>

            {/* Movie Title & Poster Badge inside Header */}
            <div className="absolute bottom-4 left-6 right-6 flex items-end gap-5 z-10">
              {posterUrl && (
                <div className="h-28 w-20 sm:h-36 sm:w-24 flex-shrink-0 overflow-hidden rounded-xl border-2 border-white/20 shadow-xl">
                  <img src={posterUrl} alt={movie.title} className="h-full w-full object-cover" />
                </div>
              )}
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 text-xs font-semibold text-amber-400 uppercase tracking-wider mb-1">
                  {movie.genres?.length ? movie.genres.slice(0, 3).join(" • ") : "Movie"}
                </div>
                <h2 className="text-2xl sm:text-3xl font-extrabold text-white truncate leading-tight">
                  {movie.title}
                </h2>
                <div className="flex items-center gap-4 text-xs font-medium text-slate-300 mt-1.5">
                  {releaseYear && (
                    <span className="flex items-center gap-1">
                      <Calendar size={13} className="text-purple-400" />
                      {releaseYear}
                    </span>
                  )}
                  {movie.vote_average ? (
                    <span className="flex items-center gap-1 font-bold text-amber-300 bg-amber-500/10 border border-amber-500/30 px-2 py-0.5 rounded-full">
                      <Star size={13} className="fill-amber-400 text-amber-400" />
                      {movie.vote_average.toFixed(1)} / 10
                    </span>
                  ) : null}
                </div>
              </div>
            </div>
          </div>

          {/* Modal Content Body */}
          <div className="p-6 space-y-5">
            {/* Tagline */}
            {movie.tagline && (
              <p className="text-sm italic text-purple-300/90 font-serif border-l-2 border-purple-500/50 pl-3">
                "{movie.tagline}"
              </p>
            )}

            {/* Vibe Match Reason */}
            {movie.vibe_match_reason && (
              <div className="rounded-2xl border border-purple-500/20 bg-purple-950/20 p-4 backdrop-blur-sm">
                <div className="flex items-center gap-2 text-xs font-bold text-purple-300 uppercase tracking-wider mb-1">
                  <Sparkles size={14} className="text-purple-400" />
                  Why this fits your mood
                </div>
                <p className="text-sm text-slate-200 leading-relaxed font-sans">
                  {movie.vibe_match_reason}
                </p>
              </div>
            )}

            {/* Overview */}
            {movie.overview && (
              <div className="space-y-1">
                <h4 className="text-xs font-bold text-slate-400 uppercase tracking-wider">Synopsis</h4>
                <p className="text-sm text-slate-300 leading-relaxed line-clamp-4">
                  {movie.overview}
                </p>
              </div>
            )}

            {/* Redirect Action Section */}
            <div className="pt-3 border-t border-white/10">
              <p className="text-center text-xs font-semibold text-slate-400 mb-4">
                Where would you like to watch or view details for <span className="text-white font-bold">{movie.title}</span>?
              </p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {/* Netflix Button */}
                <button
                  onClick={handleNetflixRedirect}
                  className="group relative flex items-center justify-center gap-3 py-3.5 px-4 rounded-2xl bg-red-600/90 hover:bg-red-600 text-white font-bold text-sm shadow-lg shadow-red-900/30 hover:shadow-red-900/50 hover:scale-[1.02] active:scale-[0.98] transition-all duration-200 border border-red-500/30"
                >
                  <PlayCircle size={18} className="text-white fill-white/20 group-hover:scale-110 transition-transform" />
                  <span>Watch on Netflix</span>
                  <ExternalLink size={14} className="opacity-70 group-hover:opacity-100 transition-opacity ml-auto" />
                </button>

                {/* IMDb Button */}
                <button
                  onClick={handleImdbRedirect}
                  className="group relative flex items-center justify-center gap-3 py-3.5 px-4 rounded-2xl bg-amber-500/90 hover:bg-amber-500 text-black font-bold text-sm shadow-lg shadow-amber-900/20 hover:shadow-amber-900/40 hover:scale-[1.02] active:scale-[0.98] transition-all duration-200 border border-amber-400/40"
                >
                  <Film size={18} className="text-black group-hover:scale-110 transition-transform" />
                  <span>View on IMDb</span>
                  <ExternalLink size={14} className="opacity-70 group-hover:opacity-100 transition-opacity ml-auto" />
                </button>
              </div>
            </div>
          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  );
}
