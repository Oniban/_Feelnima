"use client";

import { useState } from "react";
import MoodInput, { MoodFormData } from "@/components/MoodInput";
import MovieGrid from "@/components/MovieGrid";
import VibeWaves from "@/components/VibeWaves";
import { RedirectModal } from "@/components/RedirectModal";
import { fetchRecommendations, MovieRecommendation } from "@/utils/api";
import { useEmotion } from "@/hooks/useEmotion";

export default function Home() {
  const { analyzeText } = useEmotion();
  const [movies, setMovies] = useState<MovieRecommendation[]>([]);
  const [synthesized, setSynthesized] = useState("");
  const [emotion, setEmotion] = useState("neutral");
  const [goal, setGoal] = useState("lift");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [lastForm, setLastForm] = useState<MoodFormData | null>(null);
  const [selectedMovie, setSelectedMovie] = useState<MovieRecommendation | null>(null);

  async function getRecommendations(form: MoodFormData, isRefresh = false) {
    setLoading(true);
    setError("");

    try {
      const emotionSignal = await analyzeText(form.text);
      const queryPayload = isRefresh
        ? `${form.text} [Goal: ${form.goal}, Energy: ${form.intensity}, refresh:${Date.now()}]`
        : `${form.text} [Goal: ${form.goal}, Energy: ${form.intensity}]`;

      const response = await fetchRecommendations({
        query: queryPayload,
        emotion_signal: emotionSignal,
      });

      const detected =
        response.detected_emotion?.primary_emotion ||
        emotionSignal.primary_emotion ||
        "neutral";

      setMovies(response.results || []);
      setSynthesized(response.synthesized_query || "");
      setEmotion(detected);
      setGoal(form.goal);
      setLastForm(form);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not complete recommendations.");
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(form: MoodFormData) {
    getRecommendations(form, false);
  }

  function handleRefresh() {
    if (!lastForm || loading) return;
    getRecommendations(lastForm, true);
  }

  return (
    <main className="app-shell">
      <VibeWaves emotion={emotion} isLoading={loading} />
      <div className="noise" />

      <section className="hero">
        <h1>
          <span
            style={{
              fontFamily: '"Playfair Display", Georgia, serif',
              fontStyle: "italic",
              fontWeight: 600,
              color: "#f8f6ff",
            }}
          >
            Feel
          </span>
          <em>nima</em>
        </h1>

        <MoodInput onSubmit={handleSubmit} isLoading={loading && movies.length === 0} />
        {error && (
          <div className="error glass">
            <span>!</span>
            {error}
          </div>
        )}
      </section>

      {loading && movies.length === 0 && (
        <div className="loading-state" aria-live="polite">
          <span />
          <span />
          <span />
          <p>Tuning into your frequency…</p>
        </div>
      )}

      {movies.length > 0 && (
        <MovieGrid
          movies={movies}
          emotion={emotion}
          goal={goal}
          synthesizedQuery={synthesized}
          loading={loading}
          onRefresh={handleRefresh}
          onSelectMovie={(movie) => setSelectedMovie(movie)}
        />
      )}

      {/* Redirect Popup Modal when clicking a movie card or watch options */}
      <RedirectModal
        movie={selectedMovie}
        onClose={() => setSelectedMovie(null)}
      />
    </main>
  );
}
