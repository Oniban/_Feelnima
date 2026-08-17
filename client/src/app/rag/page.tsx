"use client";

import React, { useState, useRef } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import HeroAscii from "@/components/ui/hero-ascii";
import MoodInput, { MoodFormData } from "@/components/MoodInput";
import MovieGrid from "@/components/MovieGrid";
import RedirectModal from "@/components/RedirectModal";
import RateLimitModal from "@/components/RateLimitModal";
import {
  fetchRecommendations,
  MovieRecommendation,
  ApiError,
} from "@/utils/api";
import { useEmotion } from "@/hooks/useEmotion";
import { AlertTriangle, ArrowLeft } from "lucide-react";

export default function RagModePage() {
  const router = useRouter();
  const { analyzeText } = useEmotion();

  const [movies, setMovies] = useState<MovieRecommendation[]>([]);
  const [offset, setOffset] = useState(0);
  const [synthesized, setSynthesized] = useState("");
  const [emotion, setEmotion] = useState("neutral");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selectedMovie, setSelectedMovie] = useState<MovieRecommendation | null>(null);

  const [rateLimitState, setRateLimitState] = useState<{
    isOpen: boolean;
    message?: string;
    retryAfter?: number;
  }>({ isOpen: false });

  const resultsRef = useRef<HTMLDivElement>(null);

  async function getRecommendations(form: MoodFormData) {
    setLoading(true);
    setError("");

    try {
      const emotionSignal = await analyzeText(form.text);
      const response = await fetchRecommendations({
        query: form.text,
        emotion_signal: emotionSignal,
        target_genre: form.genre,
      });

      const detected =
        response.detected_emotion?.primary_emotion ||
        emotionSignal.primary_emotion ||
        "neutral";

      setMovies(response.results || []);
      setOffset(0);
      setSynthesized(response.synthesized_query || "");
      setEmotion(detected);

      if (response.results && response.results.length > 0) {
        setTimeout(() => {
          resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
        }, 200);
      }
    } catch (err) {
      if (err instanceof ApiError && err.isRateLimit) {
        setRateLimitState({
          isOpen: true,
          message: err.message,
          retryAfter: err.retryAfter,
        });
      } else {
        setError(err instanceof Error ? err.message : "Could not complete recommendation request.");
      }
    } finally {
      setLoading(false);
    }
  }

  function handleRefresh() {
    if (offset + 6 < movies.length) {
      setOffset((prev) => prev + 6);
    }
  }

  const displayedMovies = movies.slice(offset, offset + 6);
  const canRefresh = offset + 6 < movies.length;

  return (
    <HeroAscii showVitruvianMan={false}>
      <div className="max-w-6xl mx-auto w-full pt-2 sm:pt-4 px-1 sm:px-0 font-mono text-white">
        {/* Top Control Bar */}
        <div className="flex items-center gap-4 bg-black/90 border border-white/30 p-3 sm:p-4 mb-6 relative">
          <Link
            href="/"
            className="flex items-center gap-2 px-3 py-1.5 bg-white/10 hover:bg-white/20 border border-white/20 text-xs font-mono text-white transition-colors whitespace-nowrap"
          >
            <ArrowLeft size={14} />
            <span>SWITCH INFERENCE MODE</span>
          </Link>
        </div>

        {/* Input Section */}
        <MoodInput onSubmit={getRecommendations} isLoading={loading} mode="rag" />

        {error && (
          <div className="mt-4 p-4 bg-red-950/40 border border-red-500/40 text-red-300 text-xs flex items-center gap-3">
            <AlertTriangle size={16} />
            <span>{error}</span>
          </div>
        )}

        {/* Loading Indicator */}
        {loading && movies.length === 0 && (
          <div className="py-16 text-center text-xs text-white/60 space-y-3 font-mono">
            <div className="flex items-center justify-center gap-3 text-cyan-400">
              <div className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 bg-cyan-400 rounded-full animate-bounce [animation-delay:-0.3s]"></span>
                <span className="w-2.5 h-2.5 bg-cyan-400 rounded-full animate-bounce [animation-delay:-0.15s]"></span>
                <span className="w-2.5 h-2.5 bg-cyan-400 rounded-full animate-bounce"></span>
              </div>
              <span className="font-bold tracking-widest text-sm">
                ANALYZING EMOTION & VECTOR SEARCH...
              </span>
            </div>
            <p className="text-white/40">Synthesizing frequency and querying Qdrant vector database...</p>
          </div>
        )}

        {/* Results Section */}
        <div ref={resultsRef}>
          {movies.length > 0 && (
            <MovieGrid
              movies={displayedMovies}
              emotion={emotion}
              mode="rag"
              synthesizedQuery={synthesized}
              canRefresh={canRefresh}
              onRefresh={handleRefresh}
              onSelectMovie={(movie) => setSelectedMovie(movie)}
            />
          )}
        </div>

        {/* Redirect Modal */}
        <RedirectModal movie={selectedMovie} mode="rag" onClose={() => setSelectedMovie(null)} />

        {/* Rate Limit Modal */}
        <RateLimitModal
          isOpen={rateLimitState.isOpen}
          message={rateLimitState.message}
          retryAfter={rateLimitState.retryAfter}
          onSwitchToNormal={() => {
            setRateLimitState({ isOpen: false });
            router.push("/client");
          }}
          onClose={() => setRateLimitState({ isOpen: false })}
        />
      </div>
    </HeroAscii>
  );
}
