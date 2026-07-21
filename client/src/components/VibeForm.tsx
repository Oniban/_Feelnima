"use client";

import React, { useState, FormEvent, KeyboardEvent } from "react";
import { Sparkles, ArrowRight, CornerDownLeft } from "lucide-react";
import { motion } from "framer-motion";

interface VibeFormProps {
  disabled?: boolean;
  onSubmit: (query: string, targetGenre?: string, intent?: string, energy?: string) => Promise<void>;
}

export function VibeForm({ disabled, onSubmit }: VibeFormProps) {
  const [query, setQuery] = useState(
    "I've had a long week. I want something warm, funny and easy to disappear into..."
  );
  const [selectedIntent, setSelectedIntent] = useState<string>("Lift me up");
  const [selectedEnergy, setSelectedEnergy] = useState<string>("Balanced");
  const maxLength = 1200;

  const intents = [
    { label: "Lift me up", icon: "↗" },
    { label: "Match my mood", icon: "≈" },
    { label: "Take me elsewhere", icon: "✦" },
  ];

  const energyLevels = ["Gentle", "Balanced", "Intense"];

  async function handleSubmit(e?: FormEvent) {
    if (e) e.preventDefault();
    if (!query.trim() || disabled) return;

    // Combine user query with intent and energy for rich signal synthesis
    const fullPrompt = `${query} [Intent: ${selectedIntent}, Energy level: ${selectedEnergy}]`;
    await onSubmit(fullPrompt, undefined, selectedIntent, selectedEnergy);
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      handleSubmit();
    }
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, delay: 0.1 }}
      className="w-full max-w-4xl mx-auto my-8"
    >
      <form
        onSubmit={handleSubmit}
        className="relative overflow-hidden rounded-3xl border border-white/15 bg-[#0e121b]/80 p-6 sm:p-8 backdrop-blur-2xl shadow-2xl transition-all duration-300 hover:border-purple-500/30"
      >
        {/* Glow accent */}
        <div className="pointer-events-none absolute -top-24 -left-24 h-64 w-64 rounded-full bg-purple-600/10 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 -right-24 h-64 w-64 rounded-full bg-rose-600/10 blur-3xl" />

        {/* Textarea Header */}
        <div className="mb-3 flex items-center justify-between">
          <label htmlFor="vibe-query" className="text-sm font-semibold text-slate-300">
            How are you feeling right now?
          </label>
        </div>

        {/* Main Textarea */}
        <div className="relative mb-6 rounded-2xl border border-white/10 bg-black/40 p-4 transition-all focus-within:border-purple-500/60 focus-within:ring-2 focus-within:ring-purple-500/20">
          <textarea
            id="vibe-query"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={4}
            maxLength={maxLength}
            disabled={disabled}
            placeholder="Tell us where your head is at..."
            className="w-full bg-transparent text-slate-100 placeholder-slate-500 resize-none outline-none font-sans text-base leading-relaxed"
          />
          <div className="flex justify-end text-xs text-slate-500 font-mono">
            {query.length}/{maxLength}
          </div>
        </div>

        {/* Controls Grid */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6 pt-2 border-t border-white/10">
          {/* Intent Toggles */}
          <div className="space-y-2">
            <span className="text-[11px] font-bold tracking-wider uppercase text-slate-400">
              I WANT A FILM TO
            </span>
            <div className="flex flex-wrap items-center gap-2 p-1 rounded-2xl bg-black/30 border border-white/5">
              {intents.map((intent) => {
                const isActive = selectedIntent === intent.label;
                return (
                  <button
                    key={intent.label}
                    type="button"
                    onClick={() => setSelectedIntent(intent.label)}
                    disabled={disabled}
                    className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all duration-200 ${
                      isActive
                        ? "bg-purple-600/90 text-white shadow-md shadow-purple-900/40 border border-purple-400/40"
                        : "text-slate-400 hover:text-slate-200 hover:bg-white/5"
                    }`}
                  >
                    <span>{intent.icon}</span>
                    <span>{intent.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Energy Toggles */}
          <div className="space-y-2">
            <span className="text-[11px] font-bold tracking-wider uppercase text-slate-400">
              ENERGY
            </span>
            <div className="flex items-center gap-1.5 p-1 rounded-2xl bg-black/30 border border-white/5">
              {energyLevels.map((energy) => {
                const isActive = selectedEnergy === energy;
                return (
                  <button
                    key={energy}
                    type="button"
                    onClick={() => setSelectedEnergy(energy)}
                    disabled={disabled}
                    className={`px-4 py-2 rounded-xl text-xs font-semibold transition-all duration-200 ${
                      isActive
                        ? "bg-purple-600/90 text-white shadow-md shadow-purple-900/40 border border-purple-400/40"
                        : "text-slate-400 hover:text-slate-200 hover:bg-white/5"
                    }`}
                  >
                    {energy}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Bottom Bar: Shortcut & Submit */}
        <div className="mt-6 flex flex-col sm:flex-row items-center justify-between gap-4 pt-4 border-t border-white/5">
          <div className="hidden sm:flex items-center gap-1.5 text-xs text-slate-400">
            <kbd className="px-2 py-0.5 rounded bg-white/10 border border-white/10 text-slate-300 font-mono text-[11px]">
              Ctrl
            </kbd>
            <span>+</span>
            <kbd className="px-2 py-0.5 rounded bg-white/10 border border-white/10 text-slate-300 font-mono text-[11px]">
              Enter
            </kbd>
            <span className="ml-1 text-slate-500">to discover</span>
          </div>

          <button
            type="submit"
            disabled={disabled || !query.trim()}
            className="w-full sm:w-auto flex items-center justify-center gap-3 px-8 py-4 rounded-2xl bg-gradient-to-r from-purple-600 via-indigo-600 to-rose-600 hover:from-purple-500 hover:to-rose-500 text-white font-bold text-sm shadow-xl shadow-purple-900/30 hover:shadow-purple-900/50 hover:scale-[1.02] active:scale-[0.98] transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed border border-white/20"
          >
            <Sparkles size={17} className={disabled ? "animate-spin" : ""} />
            <span>{disabled ? "Reading the vibe..." : "Discover my films"}</span>
            <ArrowRight size={16} />
          </button>
        </div>
      </form>
    </motion.div>
  );
}
