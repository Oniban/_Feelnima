"use client";

import React, { useState, useEffect, useRef } from "react";
import HeroAscii from "@/components/ui/hero-ascii";
import MoodInput, { MoodFormData } from "@/components/MoodInput";
import MovieGrid from "@/components/MovieGrid";
import RedirectModal from "@/components/RedirectModal";
import RateLimitModal from "@/components/RateLimitModal";
import {
  fetchRecommendations,
  fetchNormalModeRecommendations,
  checkApiStatus,
  MovieRecommendation,
  ApiError,
  ApiStatus,
} from "@/utils/api";
import { useEmotion } from "@/hooks/useEmotion";
import { Sparkles, Cpu, AlertTriangle, CheckCircle2, ArrowLeft, ArrowRight, ShieldCheck, Zap } from "lucide-react";

export default function Home() {
  // Navigation / Active View State: 'landing' | 'normal' | 'rag'
  const [activeView, setActiveView] = useState<"landing" | "normal" | "rag">("landing");

  // System Diagnostics & Status
  const { analyzeText, ready: localModelReady, modelName } = useEmotion();
  const [apiStatus, setApiStatus] = useState<ApiStatus>({
    gemini_available: false,
    is_rate_limited: false,
    gemini_configured: false,
    qdrant_configured: false,
    tmdb_configured: false,
  });
  const [statusChecking, setStatusChecking] = useState(true);

  // Recommendations State
  const [movies, setMovies] = useState<MovieRecommendation[]>([]);
  const [offset, setOffset] = useState(0);
  const [synthesized, setSynthesized] = useState("");
  const [emotion, setEmotion] = useState("neutral");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selectedMovie, setSelectedMovie] = useState<MovieRecommendation | null>(null);

  // Rate Limit Modal
  const [rateLimitState, setRateLimitState] = useState<{
    isOpen: boolean;
    message?: string;
    retryAfter?: number;
  }>({ isOpen: false });

  const resultsRef = useRef<HTMLDivElement>(null);

  // Run status checks once on landing page mount
  useEffect(() => {
    async function performSystemChecks() {
      setStatusChecking(true);
      const status = await checkApiStatus();
      setApiStatus(status);
      setStatusChecking(false);
    }
    performSystemChecks();
  }, []);

  // Recommendation handler
  async function getRecommendations(form: MoodFormData, mode: "normal" | "rag") {
    setLoading(true);
    setError("");

    try {
      const emotionSignal = await analyzeText(form.text);

      let response;
      if (mode === "normal") {
        response = await fetchNormalModeRecommendations({
          query: form.text,
          emotion_signal: emotionSignal,
          target_genre: form.genre,
        });
      } else {
        response = await fetchRecommendations({
          query: form.text,
          emotion_signal: emotionSignal,
          target_genre: form.genre,
        });
      }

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

  function handleSubmit(form: MoodFormData) {
    getRecommendations(form, activeView === "normal" ? "normal" : "rag");
  }

  function handleRefresh() {
    if (offset + 3 < movies.length) {
      setOffset((prev) => prev + 3);
    } else {
      setOffset(0);
    }
  }

  const displayedMovies = movies.slice(offset, offset + 6);
  const canRefresh = movies.length > 6;

  // Render Landing Page View
  if (activeView === "landing") {
    return (
      <HeroAscii
        title="FEELNIMA AI"
        subtitle="EMOTION-DRIVEN MOVIE ENGINE"
        description="Select your preferred inference mode to discover films tailored to your emotional state."
      >
        <div className="max-w-xl lg:max-w-2xl w-full mr-auto font-mono text-white pt-2 pb-6">
          {/* Diagnostics Bar */}
          <div className="bg-black/90 border border-white/30 p-4 mb-6 relative shadow-2xl">
            <span className="absolute top-0 left-0 w-2 h-2 border-t-2 border-l-2 border-cyan-400"></span>
            <span className="absolute top-0 right-0 w-2 h-2 border-t-2 border-r-2 border-cyan-400"></span>
            <span className="absolute bottom-0 left-0 w-2 h-2 border-b-2 border-l-2 border-cyan-400"></span>
            <span className="absolute bottom-0 right-0 w-2 h-2 border-b-2 border-r-2 border-cyan-400"></span>

            <div className="flex items-center justify-between border-b border-white/10 pb-2 mb-3">
              <div className="flex items-center gap-2 text-xs">
                <ShieldCheck size={14} className="text-cyan-400" />
                <span className="font-bold text-white tracking-widest">SYSTEM DIAGNOSTICS CHECK</span>
              </div>
              <span className="text-[10px] text-white/50">STATUS: INITIALIZED</span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
              {/* Local ML Model Check */}
              <div className="flex items-center justify-between bg-white/5 p-3 border border-white/10">
                <div className="flex items-center gap-2">
                  <Cpu size={16} className="text-emerald-400" />
                  <div>
                    <div className="font-bold text-white text-[11px]">LOCAL ML MODEL</div>
                    <div className="text-[9px] text-white/50">{modelName}</div>
                  </div>
                </div>
                <div className="flex items-center gap-1.5 text-emerald-400 font-bold text-[10px] bg-emerald-500/10 px-2 py-0.5 border border-emerald-500/20">
                  <CheckCircle2 size={12} />
                  <span>LOADED & READY</span>
                </div>
              </div>

              {/* Gemini API / RAG Check */}
              <div className="flex items-center justify-between bg-white/5 p-3 border border-white/10">
                <div className="flex items-center gap-2">
                  <Zap size={16} className={apiStatus.gemini_available ? "text-cyan-400" : "text-amber-400"} />
                  <div>
                    <div className="font-bold text-white text-[11px]">GEMINI AI RAG SERVICE</div>
                    <div className="text-[9px] text-white/50">
                      {statusChecking
                        ? "Checking API Quota..."
                        : apiStatus.gemini_available
                        ? "Gemini 3.5 Flash Online"
                        : apiStatus.is_rate_limited
                        ? "Rate Limited / Quota Exhausted"
                        : "API Unavailable / Offline"}
                    </div>
                  </div>
                </div>
                {statusChecking ? (
                  <span className="text-[10px] text-white/50 animate-pulse">CHECKING...</span>
                ) : apiStatus.gemini_available ? (
                  <div className="flex items-center gap-1.5 text-cyan-400 font-bold text-[10px] bg-cyan-500/10 px-2 py-0.5 border border-cyan-500/20">
                    <CheckCircle2 size={12} />
                    <span>ACTIVE</span>
                  </div>
                ) : (
                  <div className="flex items-center gap-1.5 text-amber-400 font-bold text-[10px] bg-amber-500/10 px-2 py-0.5 border border-amber-500/20">
                    <AlertTriangle size={12} />
                    <span>{apiStatus.is_rate_limited ? "RATE LIMITED" : "UNAVAILABLE"}</span>
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Dual Mode Selector Cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* NORMAL MODE CARD */}
            <div className="group relative bg-black/90 border border-white/30 hover:border-emerald-400 transition-all duration-300 p-6 flex flex-col justify-between shadow-2xl">
              <span className="absolute top-0 left-0 w-3 h-3 border-t-2 border-l-2 border-white/60 group-hover:border-emerald-400 transition-colors"></span>
              <span className="absolute top-0 right-0 w-3 h-3 border-t-2 border-r-2 border-white/60 group-hover:border-emerald-400 transition-colors"></span>
              <span className="absolute bottom-0 left-0 w-3 h-3 border-b-2 border-l-2 border-white/60 group-hover:border-emerald-400 transition-colors"></span>
              <span className="absolute bottom-0 right-0 w-3 h-3 border-b-2 border-r-2 border-white/60 group-hover:border-emerald-400 transition-colors"></span>

              <div>
                <div className="flex items-center justify-between text-xs text-white/50 border-b border-white/10 pb-2 mb-4">
                  <span className="text-emerald-400 font-bold">MODE 01</span>
                  <span className="text-[10px] text-emerald-400 bg-emerald-500/10 px-2 py-0.5 border border-emerald-500/20">
                    ALWAYS AVAILABLE
                  </span>
                </div>

                <h3 className="text-2xl font-bold text-white mb-2 group-hover:text-emerald-400 transition-colors">
                  NORMAL MODE
                </h3>
                <p className="text-xs text-white/70 font-sans leading-relaxed mb-6">
                  Uses client-side local ML model for instant emotion detection and curated movie filtering. Runs 100% in your browser with zero API latency.
                </p>

                <div className="space-y-2 text-[11px] text-white/60 mb-6 bg-white/5 p-3 border border-white/10">
                  <div className="flex items-center justify-between">
                    <span>Engine:</span>
                    <span className="text-white">Local FeelNima Lexicon-ML</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>Latency:</span>
                    <span className="text-emerald-400">&lt; 10ms (Instant)</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>API Quota:</span>
                    <span className="text-white">Unlimited</span>
                  </div>
                </div>
              </div>

              <button
                onClick={() => setActiveView("normal")}
                className="w-full flex items-center justify-center gap-3 py-3 bg-emerald-500 hover:bg-emerald-400 text-black font-bold text-xs tracking-wider transition-all duration-200 group-hover:shadow-[0_0_15px_rgba(52,211,153,0.4)]"
              >
                <span>LAUNCH NORMAL MODE</span>
                <ArrowRight size={14} />
              </button>
            </div>

            {/* RAG MODE CARD */}
            <div
              className={`group relative bg-black/90 border transition-all duration-300 p-6 flex flex-col justify-between shadow-2xl ${
                apiStatus.gemini_available
                  ? "border-white/30 hover:border-cyan-400"
                  : "border-amber-500/40 opacity-90"
              }`}
            >
              <span className="absolute top-0 left-0 w-3 h-3 border-t-2 border-l-2 border-white/60 group-hover:border-cyan-400 transition-colors"></span>
              <span className="absolute top-0 right-0 w-3 h-3 border-t-2 border-r-2 border-white/60 group-hover:border-cyan-400 transition-colors"></span>
              <span className="absolute bottom-0 left-0 w-3 h-3 border-b-2 border-l-2 border-white/60 group-hover:border-cyan-400 transition-colors"></span>
              <span className="absolute bottom-0 right-0 w-3 h-3 border-b-2 border-r-2 border-white/60 group-hover:border-cyan-400 transition-colors"></span>

              <div>
                <div className="flex items-center justify-between text-xs text-white/50 border-b border-white/10 pb-2 mb-4">
                  <span className="text-cyan-400 font-bold">MODE 02</span>
                  {apiStatus.gemini_available ? (
                    <span className="text-[10px] text-cyan-400 bg-cyan-500/10 px-2 py-0.5 border border-cyan-500/20">
                      SYSTEM READY
                    </span>
                  ) : (
                    <span className="text-[10px] text-amber-400 bg-amber-500/10 px-2 py-0.5 border border-amber-500/20 font-bold">
                      {apiStatus.is_rate_limited ? "RATE LIMITED" : "UNAVAILABLE"}
                    </span>
                  )}
                </div>

                <h3 className="text-2xl font-bold text-white mb-2 group-hover:text-cyan-400 transition-colors">
                  RAG MODE
                </h3>
                <p className="text-xs text-white/70 font-sans leading-relaxed mb-6">
                  Powered by Gemini LLM query synthesis, Qdrant 768-dim vector embeddings search, and customized AI vibe match explanations for deep recommendations.
                </p>

                <div className="space-y-2 text-[11px] text-white/60 mb-6 bg-white/5 p-3 border border-white/10">
                  <div className="flex items-center justify-between">
                    <span>Engine:</span>
                    <span className="text-white">Gemini 3.5 + Qdrant Vector DB</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>AI Reasoning:</span>
                    <span className="text-cyan-400">Contextual Vibe Reasons</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>Status:</span>
                    <span className={apiStatus.gemini_available ? "text-cyan-400 font-bold" : "text-amber-400 font-bold"}>
                      {apiStatus.gemini_available ? "Operational" : "Rate Limited"}
                    </span>
                  </div>
                </div>
              </div>

              {apiStatus.gemini_available ? (
                <button
                  onClick={() => setActiveView("rag")}
                  className="w-full flex items-center justify-center gap-3 py-3 bg-cyan-400 hover:bg-cyan-300 text-black font-bold text-xs tracking-wider transition-all duration-200 group-hover:shadow-[0_0_15px_rgba(34,211,238,0.4)]"
                >
                  <span>LAUNCH RAG MODE</span>
                  <ArrowRight size={14} />
                </button>
              ) : (
                <button
                  disabled
                  onClick={() =>
                    setRateLimitState({
                      isOpen: true,
                      message: "Gemini API is currently rate limited or unavailable. Please use Normal Mode.",
                    })
                  }
                  className="w-full flex items-center justify-center gap-2 py-3 bg-amber-500/20 border border-amber-500/40 text-amber-400 font-bold text-xs cursor-not-allowed opacity-80"
                >
                  <AlertTriangle size={14} />
                  <span>RAG MODE (RATE LIMITED)</span>
                </button>
              )}
            </div>
          </div>
        </div>
      </HeroAscii>
    );
  }

  // Render Movie Recommendation Workspace (Normal or RAG mode)
  return (
    <HeroAscii>
      <div className="max-w-6xl mx-auto w-full pt-4 font-mono text-white">
        {/* Top Control Bar */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-black/90 border border-white/30 p-4 mb-6 relative">
          <button
            onClick={() => setActiveView("landing")}
            className="flex items-center gap-2 px-3 py-1.5 bg-white/10 hover:bg-white/20 border border-white/20 text-xs font-mono text-white transition-colors"
          >
            <ArrowLeft size={14} />
            <span>SWITCH INFERENCE MODE</span>
          </button>

          <div className="flex items-center gap-3 text-xs">
            <span className="text-white/50">ACTIVE MODE:</span>
            <div
              className={`flex items-center gap-2 px-3 py-1 font-bold text-xs border ${
                activeView === "normal"
                  ? "bg-emerald-500/10 border-emerald-500/40 text-emerald-400"
                  : "bg-cyan-500/10 border-cyan-500/40 text-cyan-400"
              }`}
            >
              <span className="w-2 h-2 rounded-full animate-ping bg-current"></span>
              <span>{activeView === "normal" ? "NORMAL MODE (CLIENT ML)" : "RAG MODE (GEMINI AI)"}</span>
            </div>
          </div>
        </div>

        {/* Input Section */}
        <MoodInput onSubmit={handleSubmit} isLoading={loading} mode={activeView} />

        {error && (
          <div className="mt-4 p-4 bg-red-950/40 border border-red-500/40 text-red-300 text-xs flex items-center gap-3">
            <AlertTriangle size={16} />
            <span>{error}</span>
          </div>
        )}

        {/* Loading Indicator */}
        {loading && movies.length === 0 && (
          <div className="py-16 text-center text-xs text-white/60 space-y-3 font-mono">
            <div className="flex items-center justify-center gap-2 text-cyan-400">
              <Sparkles className="w-5 h-5 animate-spin" />
              <span className="font-bold tracking-widest">
                {activeView === "rag" ? "ANALYZING EMOTION & VECTOR SEARCH..." : "RUNNING CLIENT ML INFERENCE..."}
              </span>
            </div>
            <p className="text-white/40">Synthesizing frequency and searching movie database...</p>
          </div>
        )}

        {/* Results Section */}
        <div ref={resultsRef}>
          {movies.length > 0 && (
            <MovieGrid
              movies={displayedMovies}
              emotion={emotion}
              mode={activeView}
              synthesizedQuery={synthesized}
              canRefresh={canRefresh}
              onRefresh={handleRefresh}
              onSelectMovie={(movie) => setSelectedMovie(movie)}
            />
          )}
        </div>

        {/* Redirect Modal */}
        <RedirectModal movie={selectedMovie} onClose={() => setSelectedMovie(null)} />

        {/* Rate Limit Modal */}
        <RateLimitModal
          isOpen={rateLimitState.isOpen}
          message={rateLimitState.message}
          retryAfter={rateLimitState.retryAfter}
          onSwitchToNormal={() => {
            setRateLimitState({ isOpen: false });
            setActiveView("normal");
          }}
          onClose={() => setRateLimitState({ isOpen: false })}
        />
      </div>
    </HeroAscii>
  );
}
