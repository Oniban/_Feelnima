"use client";

import React, { useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import HeroAscii from "@/components/ui/hero-ascii";
import MoodInput, { MoodFormData } from "@/components/MoodInput";
import MovieGrid from "@/components/MovieGrid";
import RedirectModal from "@/components/RedirectModal";
import RateLimitModal from "@/components/RateLimitModal";
import {
  ApiError,
  fetchNormalModeRecommendations,
  MovieRecommendation,
  streamRecommendations,
} from "@/utils/api";
import { useEmotion } from "@/hooks/useEmotion";
import { AlertTriangle, ArrowLeft } from "lucide-react";

type Mode = "normal" | "rag";

const PAGE_SIZE = 6;

const MODE_UI: Record<Mode, { dot: string; text: string; title: string; detail: string }> = {
  normal: {
    dot: "bg-emerald-400",
    text: "text-emerald-400",
    title: "RUNNING CLIENT ML INFERENCE...",
    detail: "Detecting emotion and filtering the movie database locally...",
  },
  rag: {
    dot: "bg-cyan-400",
    text: "text-cyan-400",
    title: "ANALYZING EMOTION & VECTOR SEARCH...",
    detail: "Detecting emotion in your browser...",
  },
};

// What the backend is doing, as reported by the stream's `stage` events.
const STAGE_TEXT: Record<string, string> = {
  synthesizing: "Gemini is rewriting your mood into a search query...",
  searching: "Hybrid search (semantic + keyword) over the Qdrant movie index...",
  ranking: "Gemini is re-ranking the candidates for your mood...",
};

export default function RecommendationView({ mode }: { mode: Mode }) {
  const router = useRouter();
  const { analyzeText } = useEmotion();

  const [movies, setMovies] = useState<MovieRecommendation[]>([]);
  const [offset, setOffset] = useState(0);
  const [synthesized, setSynthesized] = useState("");
  const [emotion, setEmotion] = useState("neutral");
  const [loading, setLoading] = useState(false);
  const [stage, setStage] = useState("");
  const [error, setError] = useState("");
  const [selectedMovie, setSelectedMovie] = useState<MovieRecommendation | null>(null);
  const [rateLimitState, setRateLimitState] = useState<{
    isOpen: boolean;
    message?: string;
    retryAfter?: number;
  }>({ isOpen: false });

  const resultsRef = useRef<HTMLDivElement>(null);

  function showResults(results: MovieRecommendation[]) {
    setMovies(results);
    setOffset(0);
    if (results.length > 0) {
      setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 200);
    }
  }

  async function getRecommendations(form: MoodFormData) {
    setLoading(true);
    setError("");
    setStage("");
    setMovies([]);
    setSynthesized("");

    try {
      const emotionSignal = await analyzeText(form.text);
      setEmotion(emotionSignal.primary_emotion || "neutral");
      const input = { query: form.text, emotion_signal: emotionSignal, target_genre: form.genre };

      if (mode === "normal") {
        showResults((await fetchNormalModeRecommendations(input)).results || []);
      } else {
        // Movies render as soon as `results` arrives; the slower vibe reasons fill in after.
        await streamRecommendations(input, {
          stage: ({ stage }) => setStage(stage),
          meta: ({ synthesized_query, detected_emotion }) => {
            setSynthesized(synthesized_query || "");
            setEmotion(detected_emotion?.primary_emotion || emotionSignal.primary_emotion || "neutral");
          },
          results: ({ results }) => showResults(results || []),
          reasons: ({ reasons }) =>
            setMovies((prev) =>
              prev.map((m) => ({ ...m, vibe_match_reason: reasons[String(m.tmdb_id)] ?? m.vibe_match_reason })),
            ),
        });
      }
    } catch (err) {
      if (err instanceof ApiError && err.isRateLimit) {
        setRateLimitState({ isOpen: true, message: err.message, retryAfter: err.retryAfter });
      } else {
        setError(err instanceof Error ? err.message : "Could not complete recommendation request.");
      }
    } finally {
      setLoading(false);
      setStage("");
    }
  }

  const ui = MODE_UI[mode];
  const displayedMovies = movies.slice(offset, offset + PAGE_SIZE);
  const canRefresh = offset + PAGE_SIZE < movies.length;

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

        <MoodInput onSubmit={getRecommendations} isLoading={loading} mode={mode} />

        {error && (
          <div className="mt-4 p-4 bg-red-950/40 border border-red-500/40 text-red-300 text-xs flex items-center gap-3">
            <AlertTriangle size={16} />
            <span>{error}</span>
          </div>
        )}

        {loading && movies.length === 0 && (
          <div className="py-16 text-center text-xs text-white/60 space-y-3 font-mono" aria-live="polite">
            <div className={`flex items-center justify-center gap-3 ${ui.text}`}>
              <div className="flex items-center gap-1.5">
                <span className={`w-2.5 h-2.5 ${ui.dot} rounded-full animate-bounce [animation-delay:-0.3s]`}></span>
                <span className={`w-2.5 h-2.5 ${ui.dot} rounded-full animate-bounce [animation-delay:-0.15s]`}></span>
                <span className={`w-2.5 h-2.5 ${ui.dot} rounded-full animate-bounce`}></span>
              </div>
              <span className="font-bold tracking-widest text-sm">{ui.title}</span>
            </div>
            <p className="text-white/40">{STAGE_TEXT[stage] ?? ui.detail}</p>
          </div>
        )}

        <div ref={resultsRef}>
          {movies.length > 0 && (
            <MovieGrid
              movies={displayedMovies}
              emotion={emotion}
              mode={mode}
              synthesizedQuery={synthesized}
              canRefresh={canRefresh}
              onRefresh={() => canRefresh && setOffset((prev) => prev + PAGE_SIZE)}
              onSelectMovie={setSelectedMovie}
            />
          )}
        </div>

        <RedirectModal movie={selectedMovie} mode={mode} onClose={() => setSelectedMovie(null)} />

        {mode === "rag" && (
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
        )}
      </div>
    </HeroAscii>
  );
}
