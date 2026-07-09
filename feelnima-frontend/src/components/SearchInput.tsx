"use client";

import { Film, Search, SlidersHorizontal } from "lucide-react";
import { FormEvent, useState } from "react";

export function SearchInput({
  disabled,
  onSubmit,
}: {
  disabled?: boolean;
  onSubmit: (query: string, targetGenre?: string) => Promise<void>;
}) {
  const [query, setQuery] = useState("I want a slow, rainy mystery");
  const [targetGenre, setTargetGenre] = useState("");

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    await onSubmit(query, targetGenre || undefined);
  }

  return (
    <form className="search-panel" onSubmit={handleSubmit}>
      <div className="field-group query-field">
        <label htmlFor="movie-query">Mood and movie request</label>
        <div className="input-shell">
          <Film size={19} aria-hidden />
          <input
            id="movie-query"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="slow, rainy mystery with emotional tension"
            minLength={2}
            disabled={disabled}
          />
        </div>
      </div>
      <div className="search-row">
        <div className="field-group">
          <label htmlFor="genre-filter">Optional genre</label>
          <div className="input-shell compact">
            <SlidersHorizontal size={18} aria-hidden />
            <input
              id="genre-filter"
              value={targetGenre}
              onChange={(event) => setTargetGenre(event.target.value)}
              placeholder="Neo-noir"
              aria-label="Optional genre filter"
              disabled={disabled}
            />
          </div>
        </div>
        <button type="submit" disabled={disabled}>
          <Search size={18} aria-hidden />
          Find films
        </button>
      </div>
    </form>
  );
}
