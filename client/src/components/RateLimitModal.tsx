"use client";

import React, { useEffect, useState } from "react";

interface RateLimitModalProps {
  isOpen: boolean;
  onClose: () => void;
  message?: string;
  retryAfter?: number;
}

export function RateLimitModal({ isOpen, onClose, message, retryAfter }: RateLimitModalProps) {
  const [countdown, setCountdown] = useState<number | null>(retryAfter || null);

  useEffect(() => {
    if (!isOpen) return;
    setCountdown(retryAfter || null);
    if (!retryAfter) return;

    const timer = setInterval(() => {
      setCountdown((prev) => {
        if (prev === null || prev <= 1) {
          clearInterval(timer);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(timer);
  }, [isOpen, retryAfter]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-md animate-fade-in">
      <div
        className="relative w-full max-w-md overflow-hidden rounded-3xl border border-amber-500/30 bg-[#0f111a] p-6 text-left shadow-2xl shadow-amber-900/20"
        role="dialog"
        aria-modal="true"
        aria-labelledby="rate-limit-title"
      >
        {/* Glow ambient background behind modal */}
        <div className="pointer-events-none absolute -top-20 -right-20 h-48 w-48 rounded-full bg-amber-500/10 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-20 -left-20 h-48 w-48 rounded-full bg-purple-500/10 blur-3xl" />

        {/* Header Icon */}
        <div className="flex items-center gap-3 mb-4">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-500/15 text-amber-400 border border-amber-500/30">
            <svg
              className="w-6 h-6"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
              xmlns="http://www.w3.org/2000/svg"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
              />
            </svg>
          </div>
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider text-amber-400">
              API Limit Reached
            </span>
            <h3 id="rate-limit-title" className="text-lg font-bold text-white">
              Gemini API Rate Limit
            </h3>
          </div>
        </div>

        {/* Body content */}
        <p className="text-sm text-slate-300 leading-relaxed mb-4">
          {message ||
            "The Gemini AI API rate limit (per-minute or daily quota) has been reached. Please wait a moment before sending another request."}
        </p>

        {countdown !== null && countdown > 0 && (
          <div className="mb-5 flex items-center justify-between rounded-xl bg-amber-950/30 border border-amber-500/20 px-4 py-2.5 text-xs text-amber-300">
            <span>Recommended wait time:</span>
            <span className="font-mono font-bold text-sm text-amber-400">{countdown}s</span>
          </div>
        )}

        {/* Footer actions */}
        <div className="flex justify-end pt-2">
          <button
            onClick={onClose}
            className="w-full sm:w-auto px-6 py-2.5 rounded-xl bg-gradient-to-r from-amber-500 to-purple-600 text-white font-semibold text-sm hover:from-amber-400 hover:to-purple-500 transition-all duration-200 shadow-lg shadow-purple-900/40"
          >
            Got it, I'll wait
          </button>
        </div>
      </div>
    </div>
  );
}
