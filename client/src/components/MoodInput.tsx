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
    <div className="relative w-full p-4 font-mono text-white border shadow-2xl bg-black/90 border-white/30 sm:p-6">
      {/* Technical Corner Framing */}
      <span className="absolute top-0 left-0 w-3 h-3 border-t-2 border-l-2 border-white/60"></span>
      <span className="absolute top-0 right-0 w-3 h-3 border-t-2 border-r-2 border-white/60"></span>
      <span className="absolute bottom-0 left-0 w-3 h-3 border-b-2 border-l-2 border-white/60"></span>
      <span className="absolute bottom-0 right-0 w-3 h-3 border-b-2 border-r-2 border-white/60"></span>

      {/* Top Status Indicator */}
      <div className="flex items-center justify-between text-[10px] text-white/50 border-b border-white/10 pb-2 mb-4">
        <div className="flex items-center gap-2">
          <span className="font-bold uppercase text-cyan-400">
            {mode === "rag" ? "RAG ENGINE" : "LOCAL ML ENGINE"}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span>LIMIT: 1200 CHAR</span>
          <span className="text-white/40">|</span>
          <span className="text-white/80">{text.length}/1200</span>
        </div>
      </div>

      {/* Textarea Prompt Input */}
      <div className="relative mb-4 transition-colors border bg-white/5 border-white/20 focus-within:border-cyan-400">
        <textarea
          id="mood"
          placeholder="Enter your current mood, desired vibe, or cinematic theme (e.g. 'rainy solitary night searching for mystery')..."
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={handleKeyDown}
          maxLength={1200}
          disabled={isLoading}
          rows={4}
          className="w-full p-4 font-mono text-xs leading-relaxed text-white bg-transparent resize-none sm:text-sm placeholder-white/40 focus:outline-none"
        />
      </div>

      {/* Quick Prompts */}
      <div className="flex flex-col items-stretch gap-2 mb-4 sm:flex-row sm:flex-wrap sm:items-center">
        <span className="text-[10px] text-white/40 flex items-center gap-1 py-1 sm:w-auto">
          <Sparkles size={11} className="text-cyan-400" /> SUGGESTIONS:
        </span>
        {PRESET_PROMPTS.map((preset, idx) => (
          <button
            key={idx}
            type="button"
            onClick={() => setText(preset)}
            className="w-full text-[10px] text-white/70 bg-white/5 hover:bg-white/15 border border-white/15 px-2.5 py-1 transition-colors text-left truncate sm:w-auto sm:max-w-[240px]"
          >
            &quot;{preset}&quot;
          </button>
        ))}
      </div>

      {/* Action Controls Row */}
      <div className="flex flex-col items-stretch justify-between gap-3 pt-2 border-t sm:flex-row sm:items-center border-white/10">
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
            <div className="absolute left-0 z-50 w-64 p-2 mb-2 overflow-y-auto bg-black border shadow-2xl bottom-full max-h-60 border-white/40">
              <div className="text-[9px] text-white/40 uppercase tracking-widest px-2 py-1 border-b border-white/10 mb-1">
                SELECT GENRE
              </div>
              {AVAILABLE_GENRES.map((g) => {
                const isSelected = selectedGenre === g;
                return (
                  <button
                    key={g}
                    type="button"
                    className={`w-full flex items-center justify-between px-3 py-1.5 text-xs text-left hover:bg-white hover:text-black transition-colors ${isSelected ? "bg-cyan-400/20 text-cyan-300 font-bold" : "text-white/80"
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
              <span className="flex items-center gap-1">
                <span className="w-1.5 h-1.5 bg-black rounded-full animate-bounce [animation-delay:-0.3s]"></span>
                <span className="w-1.5 h-1.5 bg-black rounded-full animate-bounce [animation-delay:-0.15s]"></span>
                <span className="w-1.5 h-1.5 bg-black rounded-full animate-bounce"></span>
              </span>
            </div>
          ) : (
            <>
              <span>GENERATE RECOMMENDATIONS</span>
              <ArrowRight size={14} className="transition-transform group-hover:translate-x-1" />
            </>
          )}
        </button>
      </div>
    </div>
  );
}

export default MoodInput;
