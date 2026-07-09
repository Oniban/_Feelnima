"use client";

import { useCallback, useEffect, useState } from "react";

const EMOTION_LEXICON: Record<string, string[]> = {
  melancholic: ["sad", "lonely", "rain", "rainy", "slow", "somber", "grief", "quiet"],
  fear: ["dark", "scary", "fear", "tense", "thriller", "mystery", "danger", "haunted"],
  hopeful: ["hope", "warm", "uplifting", "kind", "gentle", "funny", "happy", "comfort"],
  angry: ["angry", "rage", "revenge", "furious", "betrayal", "violent"],
};

export function useEmotion() {
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(false);
  }, []);

  const analyzeText = useCallback(
    async (text: string) => {
      const words = text.toLowerCase().split(/\W+/);
      const scores = Object.entries(EMOTION_LEXICON).map(([emotion, vocabulary]) => ({
        emotion,
        score: words.filter((word) => vocabulary.includes(word)).length,
      }));
      const best = scores.sort((left, right) => right.score - left.score)[0];
      if (!best?.score) return { primary_emotion: "neutral", intensity: 0.5 };
      return { primary_emotion: best.emotion, intensity: Math.min(1, 0.45 + best.score * 0.15) };
    },
    [],
  );

  return { analyzeText, ready: true, loading };
}
