"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import HeroAscii from "@/components/ui/hero-ascii";
import RateLimitModal from "@/components/RateLimitModal";
import { checkApiStatus, ApiStatus } from "@/utils/api";
import { AlertTriangle, ArrowRight } from "lucide-react";

export default function Home() {
  const router = useRouter();
  const [apiStatus, setApiStatus] = useState<ApiStatus>({
    gemini_available: false,
    is_rate_limited: false,
    gemini_configured: false,
    qdrant_configured: false,
    tmdb_configured: false,
  });

  const [rateLimitState, setRateLimitState] = useState<{
    isOpen: boolean;
    message?: string;
    retryAfter?: number;
  }>({ isOpen: false });

  const [statusChecked, setStatusChecked] = useState(false);

  // Run system status check on mount
  useEffect(() => {
    async function performSystemChecks() {
      const status = await checkApiStatus();
      setApiStatus(status);
      setStatusChecked(true);
    }
    performSystemChecks();
  }, []);

  const ragAvailable = apiStatus.gemini_available && apiStatus.qdrant_configured && apiStatus.tmdb_configured;
  const ragStatusLabel = !statusChecked
    ? "Checking..."
    : ragAvailable
      ? "Available"
      : apiStatus.is_rate_limited || apiStatus.global_rag_retry_after
        ? "Rate Limited"
        : "Offline";

  return (
    <HeroAscii showVitruvianMan={true}>
      <div className="w-full max-w-xl lg:max-w-2xl mr-auto font-mono text-white pt-2 pb-6">
        <h1 className="mb-3 max-w-xl text-3xl font-bold leading-tight tracking-tight sm:text-4xl lg:text-5xl">
          Find a movie that fits your mood
        </h1>
        <p className="mb-7 max-w-lg text-sm leading-relaxed text-white/70">
          Describe what you feel like watching, then choose quick picks or a deeper search.
        </p>
        {/* Dual Mode Selector Cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* NORMAL MODE CARD */}
          <div className="group relative bg-black/90 border border-white/30 hover:border-emerald-400 transition-all duration-300 p-6 flex flex-col justify-between shadow-2xl">
            <span className="absolute top-0 left-0 w-3 h-3 border-t-2 border-l-2 border-white/60 group-hover:border-emerald-400 transition-colors"></span>
            <span className="absolute top-0 right-0 w-3 h-3 border-t-2 border-r-2 border-white/60 group-hover:border-emerald-400 transition-colors"></span>
            <span className="absolute bottom-0 left-0 w-3 h-3 border-b-2 border-l-2 border-white/60 group-hover:border-emerald-400 transition-colors"></span>
            <span className="absolute bottom-0 right-0 w-3 h-3 border-b-2 border-r-2 border-white/60 group-hover:border-emerald-400 transition-colors"></span>

            <div>
              <h3 className="text-2xl font-bold text-white mb-2 pt-2 group-hover:text-emerald-400 transition-colors">
                NORMAL MODE
              </h3>
              <p className="text-xs text-white/70 font-sans leading-relaxed mb-6">
                Get quick movie picks based on your mood and genre. Emotion detection runs in your browser.
              </p>

              <div className="space-y-2 text-[11px] text-white/60 mb-6 bg-white/5 p-3 border border-white/10">
                <div className="grid grid-cols-[auto_1fr] gap-x-3 items-baseline">
                  <span className="whitespace-nowrap">Engine:</span>
                  <span className="text-white text-right">DistilBERT (ONNX)</span>
                </div>
                <div className="grid grid-cols-[auto_1fr] gap-x-3 items-baseline">
                  <span className="whitespace-nowrap">Fallback:</span>
                  <span className="text-white text-right">Keyword matching</span>
                </div>
              </div>
            </div>

            <Link
              href="/client"
              className="w-full flex items-center justify-center gap-3 py-3 bg-emerald-500 hover:bg-emerald-400 text-black font-bold text-xs tracking-wider transition-all duration-200 group-hover:shadow-[0_0_15px_rgba(52,211,153,0.4)]"
            >
              <span>LAUNCH NORMAL MODE</span>
              <ArrowRight size={14} />
            </Link>
          </div>

          {/* RAG MODE CARD */}
          <div
            className={`group relative bg-black/90 border transition-all duration-300 p-6 flex flex-col justify-between shadow-2xl ${
              ragAvailable
                ? "border-white/30 hover:border-cyan-400"
                : "border-amber-500/40 opacity-90"
            }`}
          >
            <span className="absolute top-0 left-0 w-3 h-3 border-t-2 border-l-2 border-white/60 group-hover:border-cyan-400 transition-colors"></span>
            <span className="absolute top-0 right-0 w-3 h-3 border-t-2 border-r-2 border-white/60 group-hover:border-cyan-400 transition-colors"></span>
            <span className="absolute bottom-0 left-0 w-3 h-3 border-b-2 border-l-2 border-white/60 group-hover:border-cyan-400 transition-colors"></span>
            <span className="absolute bottom-0 right-0 w-3 h-3 border-b-2 border-r-2 border-white/60 group-hover:border-cyan-400 transition-colors"></span>

            <div>
              <h3 className="text-2xl font-bold text-white mb-2 pt-2 group-hover:text-cyan-400 transition-colors">
                RAG MODE
              </h3>
              <p className="text-xs text-white/70 font-sans leading-relaxed mb-6">
                Search by mood, atmosphere, or theme across a larger movie catalog. Gemini can refine the picks and explain the matches.
              </p>

              <div className="space-y-2 text-[11px] text-white/60 mb-6 bg-white/5 p-3 border border-white/10">
                <div className="grid grid-cols-[auto_1fr] gap-x-3 items-baseline">
                  <span className="whitespace-nowrap">Engine:</span>
                  <span className="text-white text-right">Gemini + Qdrant</span>
                </div>
                <div className="grid grid-cols-[auto_1fr] gap-x-3 items-baseline">
                  <span className="whitespace-nowrap">Status:</span>
                  <span className={`text-right ${ragAvailable ? "text-cyan-400 font-bold" : "text-amber-400 font-bold"}`}>
                    {ragStatusLabel}
                  </span>
                </div>
              </div>
            </div>

            {ragAvailable ? (
              <Link
                href="/rag"
                className="w-full flex items-center justify-center gap-3 py-3 bg-cyan-400 hover:bg-cyan-300 text-black font-bold text-xs tracking-wider transition-all duration-200 group-hover:shadow-[0_0_15px_rgba(34,211,238,0.4)]"
              >
                <span>LAUNCH RAG MODE</span>
                <ArrowRight size={14} />
              </Link>
            ) : (
              <button
                type="button"
                onClick={() =>
                  setRateLimitState({
                    isOpen: true,
                    message: ragStatusLabel === "Rate Limited"
                      ? "RAG mode is cooling down. Try again shortly or use Normal Mode."
                      : "RAG mode is unavailable right now. You can still get picks in Normal Mode.",
                    retryAfter: apiStatus.global_rag_retry_after ?? apiStatus.gemini_retry_after ?? undefined,
                  })
                }
                disabled={!statusChecked}
                className="w-full flex items-center justify-center gap-2 py-3 bg-amber-500/20 border border-amber-500/40 text-amber-400 font-bold text-xs hover:bg-amber-500/30 transition-colors disabled:opacity-50"
              >
                <AlertTriangle size={14} />
                <span>RAG MODE ({ragStatusLabel.toUpperCase()}{statusChecked ? " - CLICK FOR INFO" : ""})</span>
              </button>
            )}
          </div>
        </div>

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
