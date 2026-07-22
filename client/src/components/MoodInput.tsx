"use client";

import React, { useState, useEffect, useRef, KeyboardEvent } from "react";
import { SlidersHorizontal, ArrowRight, Check, ChevronDown } from "lucide-react";
import "./MoodInput.css";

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

export function MoodInput({
  onSubmit,
  isLoading,
}: {
  onSubmit: (form: MoodFormData) => void;
  isLoading?: boolean;
}) {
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
    <div className="mood-panel-minimal glass">
      <div className="textarea-wrap">
        <textarea
          id="mood"
          placeholder="I've had a long week. I want something warm, funny and easy to disappear into…"
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={handleKeyDown}
          maxLength={1200}
          disabled={isLoading}
          rows={4}
        />
        <span className="character-count">{text.length}/1200</span>
      </div>

      {/* Two Buttons Row: Left (Genre Selector), Right (Enter / Submit) */}
      <div className="actions-row">
        {/* Left Button: Genre Selector */}
        <div className="genre-dropdown-container" ref={dropdownRef}>
          <button
            type="button"
            className={`genre-button ${selectedGenre !== "All Genres" ? "has-selection" : ""}`}
            onClick={() => setIsGenreOpen(!isGenreOpen)}
            disabled={isLoading}
            aria-expanded={isGenreOpen}
          >
            <SlidersHorizontal size={15} />
            <span>{selectedGenre === "All Genres" ? "Set Genre" : selectedGenre}</span>
            <ChevronDown size={14} className={`chevron-icon ${isGenreOpen ? "rotated" : ""}`} />
          </button>

          {isGenreOpen && (
            <div className="genre-menu">
              <div className="genre-menu-header">Filter by Genre</div>
              <div className="genre-menu-grid">
                {AVAILABLE_GENRES.map((g) => {
                  const isSelected = selectedGenre === g;
                  return (
                    <button
                      key={g}
                      type="button"
                      className={`genre-option ${isSelected ? "selected" : ""}`}
                      onClick={() => {
                        setSelectedGenre(g);
                        setIsGenreOpen(false);
                      }}
                    >
                      <span>{g}</span>
                      {isSelected && <Check size={14} className="check-icon" />}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Right Button: Submit / Enter */}
        <button
          type="button"
          className="discover-button-minimal"
          onClick={submit}
          disabled={!text.trim() || isLoading}
        >
          <span>{isLoading ? "Searching..." : "Discover Films"}</span>
          {isLoading ? (
            <span className="button-spinner" />
          ) : (
            <ArrowRight size={16} />
          )}
        </button>
      </div>
    </div>
  );
}

export default MoodInput;
