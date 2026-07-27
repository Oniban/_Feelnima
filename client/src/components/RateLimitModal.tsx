"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, Clock, ArrowRight } from "lucide-react";

interface RateLimitModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSwitchToNormal?: () => void;
  message?: string;
  retryAfter?: number;
}

export function RateLimitModal({
  isOpen,
  onClose,
  onSwitchToNormal,
  message,
  retryAfter,
}: RateLimitModalProps) {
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
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/85 backdrop-blur-md font-mono animate-fade-in">
      <div
        className="relative w-full max-w-md bg-black border border-amber-500/50 p-6 text-left shadow-2xl text-white"
        role="dialog"
        aria-modal="true"
      >
        {/* Corner Accents */}
        <div className="absolute top-0 left-0 w-3 h-3 border-t-2 border-l-2 border-amber-400"></div>
        <div className="absolute top-0 right-0 w-3 h-3 border-t-2 border-r-2 border-amber-400"></div>
        <div className="absolute bottom-0 left-0 w-3 h-3 border-b-2 border-l-2 border-amber-400"></div>
        <div className="absolute bottom-0 right-0 w-3 h-3 border-b-2 border-r-2 border-amber-400"></div>

        {/* Header Icon & Title */}
        <div className="flex items-center gap-3 mb-4 border-b border-amber-500/20 pb-3">
          <div className="p-2.5 bg-amber-500/10 border border-amber-500/30 text-amber-400">
            <AlertTriangle size={22} />
          </div>
          <div>
            <span className="text-[10px] text-amber-400 uppercase tracking-widest block font-bold">
              SYS.WARN // RATE_LIMITED
            </span>
            <h3 className="text-base font-bold text-white tracking-wider">
              GEMINI API QUOTA EXHAUSTED
            </h3>
          </div>
        </div>

        {/* Message */}
        <p className="text-xs text-white/80 leading-relaxed mb-4 font-sans">
          {message ||
            "The Gemini AI API free-tier quota has been temporarily reached. RAG Mode search requires active Gemini synthesis."}
        </p>

        {/* Countdown */}
        {countdown !== null && countdown > 0 && (
          <div className="mb-5 flex items-center justify-between border border-amber-500/30 bg-amber-500/5 px-4 py-2.5 text-xs text-amber-300">
            <span className="flex items-center gap-1.5 text-[11px]">
              <Clock size={14} /> RECOVERY COOLDOWN:
            </span>
            <span className="font-bold text-sm text-amber-400">{countdown}s</span>
          </div>
        )}

        {/* Action Buttons */}
        <div className="flex flex-col sm:flex-row gap-3 pt-2">
          {onSwitchToNormal && (
            <button
              onClick={() => {
                onClose();
                onSwitchToNormal();
              }}
              className="flex-1 flex items-center justify-center gap-2 py-2.5 px-4 bg-amber-500 text-black font-bold text-xs hover:bg-amber-400 transition-colors"
            >
              <span>SWITCH TO NORMAL MODE</span>
              <ArrowRight size={14} />
            </button>
          )}
          <button
            onClick={onClose}
            className="px-4 py-2.5 border border-white/30 text-white/70 hover:text-white hover:border-white font-mono text-xs transition-colors"
          >
            DISMISS
          </button>
        </div>
      </div>
    </div>
  );
}

export default RateLimitModal;
