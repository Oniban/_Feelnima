"use client";

import React from "react";
import { MovieRecommendation } from "@/utils/api";
import MovieCard from "./MovieCard";
import { RefreshCw, Sparkles } from "lucide-react";

interface MovieGridProps {
  movies: MovieRecommendation[];
  emotion?: string;
  mode?: "normal" | "rag";
  synthesizedQuery?: string;
  canRefresh?: boolean;
  onRefresh: () => void;
  onSelectMovie?: (movie: MovieRecommendation) => void;
}

export function MovieGrid({
  movies,
  emotion = "neutral",
  mode = "rag",
  synthesizedQuery,
  canRefresh = true,
  onRefresh,
  onSelectMovie,
}: MovieGridProps) {
  return (
    <section className="w-full max-w-7xl mx-auto px-4 py-8 font-mono text-white">
      {/* Header Bar */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-white/20 pb-4 mb-8">
        <div>
          <div className="flex items-center gap-2 text-xs text-white/50 mb-1">
            <span className="text-cyan-400 font-bold">002 // RESULTS</span>
            <span>-</span>
            <span className="uppercase text-white/80">
              DETECTION: {emotion.toUpperCase()} MOOD
            </span>
          </div>
          <h2 className="text-xl md:text-3xl font-bold tracking-wider text-white">
            CURATED SELECTION
            <span className="text-cyan-400 text-sm md:text-base font-normal block md:inline md:ml-3">
              ({movies.length} FILMS MATCHED)
            </span>
          </h2>
        </div>

        {canRefresh && (
          <button
            onClick={onRefresh}
            className="flex items-center justify-center gap-2 px-4 py-2 bg-transparent border border-white/30 hover:border-white text-white text-xs font-mono transition-colors group"
          >
            <RefreshCw size={14} className="group-hover:rotate-180 transition-transform duration-500 text-cyan-400" />
            <span>CYCLE NEXT VIBE</span>
          </button>
        )}
      </div>

      {/* Synthesized Search Query Banner (RAG mode) */}
      {synthesizedQuery && (
        <div className="mb-8 p-4 bg-white/5 border border-white/20 text-xs leading-relaxed">
          <div className="flex items-center gap-2 text-cyan-400 font-bold uppercase tracking-widest text-[10px] mb-1">
            <Sparkles size={13} />
            {mode === "rag" ? "GEMINI SYNTHESIZED NEURAL PROMPT" : "LOCAL EMOTION FILTER SUMMARY"}
          </div>
          <p className="text-white/80 font-sans italic">{synthesizedQuery}</p>
        </div>
      )}

      {/* Movie Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
        {movies.map((movie, index) => (
          <MovieCard
            key={movie.tmdb_id || index}
            movie={movie}
            index={index}
            mode={mode}
            onSelect={onSelectMovie}
          />
        ))}
      </div>
    </section>
  );
}

export default MovieGrid;
