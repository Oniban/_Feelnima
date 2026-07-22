"use client";

import { useState, useRef } from "react";
import MoodInput, { MoodFormData } from "@/components/MoodInput";
import MovieGrid from "@/components/MovieGrid";
import VibeWaves from "@/components/VibeWaves";
import { RedirectModal } from "@/components/RedirectModal";
import { RateLimitModal } from "@/components/RateLimitModal";
import { BackgroundGradient } from "@/components/ui/BackgroundGradient";
import { AnimatedGradientBackground } from "@/components/ui/AnimatedGradientBackground";
import { fetchRecommendations, MovieRecommendation, ApiError } from "@/utils/api";
import { useEmotion } from "@/hooks/useEmotion";

export default function Home() {
  const { analyzeText } = useEmotion();
  const [movies, setMovies] = useState<MovieRecommendation[]>([]);
  const [synthesized, setSynthesized] = useState("");
  const [emotion, setEmotion] = useState("neutral");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [lastForm, setLastForm] = useState<MoodFormData | null>(null);
  const [selectedMovie, setSelectedMovie] = useState<MovieRecommendation | null>(null);

  // Gemini / App Rate Limit Modal State
  const [rateLimitState, setRateLimitState] = useState<{
    isOpen: boolean;
    message?: string;
    retryAfter?: number;
  }>({ isOpen: false });

  const resultsRef = useRef<HTMLDivElement>(null);

  async function getRecommendations(form: MoodFormData, isRefresh = false) {
    setLoading(true);
    setError("");

    try {
      const emotionSignal = await analyzeText(form.text);
      const queryPayload = isRefresh
        ? `${form.text} [Refresh:${Date.now()}]`
        : form.text;

      const response = await fetchRecommendations({
        query: queryPayload,
        emotion_signal: emotionSignal,
        target_genre: form.genre,
      });

      const detected =
        response.detected_emotion?.primary_emotion ||
        emotionSignal.primary_emotion ||
        "neutral";

      setMovies(response.results || []);
      setSynthesized(response.synthesized_query || "");
      setEmotion(detected);
      setLastForm(form);

      // Scroll screen downwards on successful search
      if (response.results && response.results.length > 0) {
        setTimeout(() => {
          resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
        }, 200);
      }
    } catch (err) {
      if (err instanceof ApiError && err.isRateLimit) {
        setRateLimitState({
          isOpen: true,
          message: err.message,
          retryAfter: err.retryAfter,
        });
      } else {
        setError(err instanceof Error ? err.message : "Could not complete recommendations.");
      }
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
    <AnimatedGradientBackground>
      <main className="app-shell min-h-screen relative flex flex-col justify-between">
        <VibeWaves emotion={emotion} isLoading={loading} />
        <div className="noise" />

        <section className={`hero ${movies.length > 0 ? "has-results" : ""}`}>
          <h1 className="hero-title">
            <span
              style={{
                fontFamily: '"Playfair Display", Georgia, serif',
                fontStyle: "italic",
                fontWeight: 600,
                color: "#f8f6ff",
                display: "inline-block",
                paddingRight: "0.15em",
                overflow: "visible",
              }}
            >
              Feel
            </span>
            <em>nima</em>
          </h1>

          <BackgroundGradient containerClassName="w-full max-w-[780px]">
            <MoodInput onSubmit={handleSubmit} isLoading={loading && movies.length === 0} />
          </BackgroundGradient>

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

        <div ref={resultsRef} className="scroll-mt-10">
          {movies.length > 0 && (
            <MovieGrid
              movies={movies}
              emotion={emotion}
              synthesizedQuery={synthesized}
              loading={loading}
              onRefresh={handleRefresh}
              onSelectMovie={(movie) => setSelectedMovie(movie)}
            />
          )}
        </div>

        {/* Redirect Modal when clicking a movie card */}
        <RedirectModal
          movie={selectedMovie}
          onClose={() => setSelectedMovie(null)}
        />

        {/* Rate Limit Pop Up Modal for Gemini Rate Limits */}
        <RateLimitModal
          isOpen={rateLimitState.isOpen}
          message={rateLimitState.message}
          retryAfter={rateLimitState.retryAfter}
          onClose={() => setRateLimitState({ isOpen: false })}
        />
      </main>
    </AnimatedGradientBackground>
  );
}
