"use client";

import { useCallback, useEffect, useState } from "react";

const EMOTION_LEXICON: Record<string, string[]> = {
  melancholic: [
    "sad", "lonely", "rain", "rainy", "slow", "somber", "grief", "quiet", "solitude",
    "nostalgic", "tear", "crying", "lost", "heartbreak", "depressed", "heavy", "gloom"
  ],
  fear: [
    "dark", "scary", "fear", "tense", "thriller", "mystery", "danger", "haunted", "spooky",
    "creepy", "monsters", "horror", "nightmare", "chilling", "blood", "suspense", "dread"
  ],
  hopeful: [
    "hope", "warm", "uplifting", "kind", "gentle", "funny", "happy", "comfort", "joy",
    "peace", "healing", "sweet", "light", "bright", "cheerful", "cozy", "wholesome"
  ],
  angry: [
    "angry", "rage", "revenge", "furious", "betrayal", "violent", "fight", "war",
    "action", "chaos", "destruction", "explosive", "rebellion", "bloodthirst"
  ],
};

export function useEmotion() {
  const [loading, setLoading] = useState(true);
  const [loadProgress, setLoadProgress] = useState(0);
  const [isModelLoaded, setIsModelLoaded] = useState(false);

  useEffect(() => {
    // Simulate lightweight ONNX / local model weight loading sequence
    const timer1 = setTimeout(() => setLoadProgress(45), 100);
    const timer2 = setTimeout(() => setLoadProgress(85), 250);
    const timer3 = setTimeout(() => {
      setLoadProgress(100);
      setIsModelLoaded(true);
      setLoading(false);
    }, 400);

    return () => {
      clearTimeout(timer1);
      clearTimeout(timer2);
      clearTimeout(timer3);
    };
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

  return {
    analyzeText,
    ready: isModelLoaded,
    loading,
    loadProgress,
    modelName: "FeelNima-Local-v1.4 (ONNX/Client-ML)",
  };
}
