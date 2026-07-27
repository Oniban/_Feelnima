"use client";

import React, { useState, useEffect, useRef, KeyboardEvent } from "react";
import { SlidersHorizontal, ArrowRight, Check, ChevronDown, Sparkles } from "lucide-react";

export interface MoodFormData {
  text: string;
  genre?: string;
}

const AVAILABLE_GENRES = [
  "All Genres",
  "Action",
  "Adventure",
  "Animation",
  "Comedy",
  "Crime",
  "Documentary",
  "Drama",
  "Family",
  "Fantasy",
  "History",
  "Horror",
  "Music",
  "Mystery",
  "Romance",
  "Science Fiction",
  "Thriller",
  "War",
  "Western",
];

const PRESET_PROMPTS = [
  "Scary psychological thriller with dark rain atmosphere",
  "Uplifting sci-fi adventure exploring space & humanity",
  "Warm cozy anime with slice-of-life humor and food",
  "Bittersweet melancholic romance on a cold evening",
];

interface MoodInputProps {
  onSubmit: (form: MoodFormData) => void;
  isLoading?: boolean;
  mode?: "normal" | "rag";
}

export function MoodInput({ onSubmit, isLoading, mode = "rag" }: MoodInputProps) {
  const [text, setText] = useState("");
  const [selectedGenre, setSelectedGenre] = useState<string>("All Genres");
  const [isGenreOpen, setIsGenreOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsGenreOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  function submit() {
    if (text.trim() && !isLoading) {
      const targetGenre = selectedGenre === "All Genres" ? undefined : selectedGenre;
      onSubmit({ text: text.trim(), genre: targetGenre });
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      submit();
    }
  }

  return (
    <div className="w-full bg-black/90 border border-white/30 p-4 sm:p-6 font-mono text-white relative shadow-2xl">
      {/* Technical Corner Framing */}
      <span className="absolute top-0 left-0 w-3 h-3 border-t-2 border-l-2 border-white/60"></span>
      <span className="absolute top-0 right-0 w-3 h-3 border-t-2 border-r-2 border-white/60"></span>
      <span className="absolute bottom-0 left-0 w-3 h-3 border-b-2 border-l-2 border-white/60"></span>
      <span className="absolute bottom-0 right-0 w-3 h-3 border-b-2 border-r-2 border-white/60"></span>

      {/* Top Status Indicator */}
      <div className="flex items-center justify-between text-[10px] text-white/50 border-b border-white/10 pb-2 mb-4">
        <div className="flex items-center gap-2">
          <span className="text-cyan-400 font-bold uppercase">
            {mode === "rag" ? "RAG NEURAL PIPELINE" : "LOCAL CLIENT-ML ENGINE"}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span>LIMIT: 1200 CHAR</span>
          <span className="text-white/40">|</span>
          <span className="text-white/80">{text.length}/1200</span>
        </div>
      </div>

      {/* Textarea Prompt Input */}
      <div className="relative mb-4 bg-white/5 border border-white/20 focus-within:border-cyan-400 transition-colors">
        <textarea
          id="mood"
          placeholder="Enter your current mood, desired vibe, or cinematic theme (e.g. 'rainy solitary night searching for mystery')..."
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={handleKeyDown}
          maxLength={1200}
          disabled={isLoading}
          rows={4}
          className="w-full bg-transparent p-4 text-xs sm:text-sm text-white placeholder-white/40 focus:outline-none resize-none leading-relaxed font-mono"
        />
      </div>

      {/* Quick Prompts */}
      <div className="flex flex-wrap gap-2 mb-4">
        <span className="text-[10px] text-white/40 flex items-center gap-1 py-1">
          <Sparkles size={11} className="text-cyan-400" /> SUGGESTIONS:
        </span>
        {PRESET_PROMPTS.map((preset, idx) => (
          <button
            key={idx}
            type="button"
            onClick={() => setText(preset)}
            className="text-[10px] text-white/70 bg-white/5 hover:bg-white/15 border border-white/15 px-2.5 py-1 transition-colors text-left truncate max-w-[240px]"
          >
            "{preset}"
          </button>
        ))}
      </div>

      {/* Action Controls Row */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 pt-2 border-t border-white/10">
        {/* Genre Selector */}
        <div className="relative" ref={dropdownRef}>
          <button
            type="button"
            className="w-full sm:w-auto flex items-center justify-between gap-2 px-4 py-2.5 bg-transparent border border-white/30 text-xs text-white hover:border-white transition-colors"
            onClick={() => setIsGenreOpen(!isGenreOpen)}
            disabled={isLoading}
          >
            <SlidersHorizontal size={14} className="text-cyan-400" />
            <span>{selectedGenre === "All Genres" ? "FILTER BY GENRE" : selectedGenre}</span>
            <ChevronDown size={14} className={`transition-transform ${isGenreOpen ? "rotate-180" : ""}`} />
          </button>

          {isGenreOpen && (
            <div className="absolute left-0 bottom-full mb-2 w-64 max-h-60 overflow-y-auto bg-black border border-white/40 z-50 p-2 shadow-2xl">
              <div className="text-[9px] text-white/40 uppercase tracking-widest px-2 py-1 border-b border-white/10 mb-1">
                SELECT GENRE
              </div>
              {AVAILABLE_GENRES.map((g) => {
                const isSelected = selectedGenre === g;
                return (
                  <button
                    key={g}
                    type="button"
                    className={`w-full flex items-center justify-between px-3 py-1.5 text-xs text-left hover:bg-white hover:text-black transition-colors ${
                      isSelected ? "bg-cyan-400/20 text-cyan-300 font-bold" : "text-white/80"
                    }`}
                    onClick={() => {
                      setSelectedGenre(g);
                      setIsGenreOpen(false);
                    }}
                  >
                    <span>{g}</span>
                    {isSelected && <Check size={14} className="text-cyan-400" />}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Submit Button */}
        <button
          type="button"
          onClick={submit}
          disabled={!text.trim() || isLoading}
          className="flex items-center justify-center gap-3 px-6 py-2.5 bg-white text-black font-bold text-xs hover:bg-cyan-400 hover:text-black transition-all disabled:opacity-40 disabled:cursor-not-allowed group"
        >
          {isLoading ? (
            <div className="flex items-center gap-2">
              <span>COMPUTING VIBE</span>
              <span className="flex gap-1 items-center">
                <span className="w-1.5 h-1.5 bg-black rounded-full animate-bounce [animation-delay:-0.3s]"></span>
                <span className="w-1.5 h-1.5 bg-black rounded-full animate-bounce [animation-delay:-0.15s]"></span>
                <span className="w-1.5 h-1.5 bg-black rounded-full animate-bounce"></span>
              </span>
            </div>
          ) : (
            <>
              <span>GENERATE RECOMMENDATIONS</span>
              <ArrowRight size={14} className="group-hover:translate-x-1 transition-transform" />
            </>
          )}
        </button>
      </div>
    </div>
  );
}

export default MoodInput;
