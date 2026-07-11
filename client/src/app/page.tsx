"use client";

import { useState } from "react";
import { Brain, Clapperboard, Sparkles } from "lucide-react";
import { MovieGrid } from "@/components/MovieGrid";
import { SearchInput } from "@/components/SearchInput";
import { fetchRecommendations, MovieRecommendation } from "@/utils/api";
import { useEmotion } from "@/hooks/useEmotion";

export default function Home() {
  const { analyzeText, ready, loading } = useEmotion();
  const [movies, setMovies] = useState<MovieRecommendation[]>([]);
  const [synthesized, setSynthesized] = useState("");
  const [status, setStatus] = useState("Ready");
  const [busy, setBusy] = useState(false);

  async function handleSearch(query: string, targetGenre?: string) {
    setBusy(true);
    setStatus("Reading the mood...");
    try {
      const emotion = await analyzeText(query);
      setStatus(`Detected ${emotion.primary_emotion}; searching the corpus...`);
      const response = await fetchRecommendations({
        query,
        emotion_signal: emotion,
        target_genre: targetGenre,
      });
      setMovies(response.results);
      setSynthesized(response.synthesized_query);
      setStatus(`Found ${response.results.length} matches`);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="app-shell">
      <section className="hero">
        <nav className="topbar" aria-label="Application status">
          <a className="brand" href="/" aria-label="FeelNima home">
            <span className="brand-mark">
              <Clapperboard size={18} aria-hidden />
            </span>
            FeelNima
          </a>
          <span className="model-pill">
            <Brain size={16} aria-hidden />
            {loading ? "Loading local model" : ready ? "Local mood model ready" : "Fallback mood mode"}
          </span>
        </nav>

        <div className="hero-grid">
          <div className="hero-copy">
            <p className="eyebrow">
              <Sparkles size={16} aria-hidden />
              Emotion-tuned discovery
            </p>
            <h1>Find the film that matches the feeling.</h1>
            <p className="hero-text">
              Describe the mood, pace, atmosphere, or emotional residue you want from a movie. FeelNima
              translates it into a richer search signal and returns recommendations with a clear vibe match.
            </p>
          </div>

          <div className="signal-panel" aria-label="Recommendation signal">
            <div>
              <span>Current signal</span>
              <strong>{status}</strong>
            </div>
            {synthesized ? <p>{synthesized}</p> : <p>Start with a mood like "quiet grief" or "sharp neon revenge".</p>}
          </div>
        </div>
      </section>

      <SearchInput disabled={busy} onSubmit={handleSearch} />

      <section className="results-header">
        <div>
          <p className="section-kicker">Curated matches</p>
          <h2>{movies.length ? `${movies.length} recommendations` : "Ready when your mood is"}</h2>
        </div>
        <span>{busy ? "Searching" : movies.length ? "Ranked by vibe fit" : "No query yet"}</span>
      </section>

      <MovieGrid movies={movies} />
    </main>
  );
}
