"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { EmotionSignal } from "@/utils/api";

const EMOTION_MODEL_ID = "affectively-ai/distilbert-base-uncased-emotion-onnx";

const MODEL_LABEL_TO_FEELNIMA: Record<string, string> = {
  sadness: "melancholic",
  joy: "hopeful",
  love: "hopeful",
  anger: "angry",
  fear: "fear",
  surprise: "neutral",
};

const EMOTION_LEXICON: Record<string, string[]> = {
  melancholic: [
    "sad", "sadness", "lonely", "rain", "rainy", "slow", "somber", "grief", "quiet", "solitude",
    "nostalgic", "tear", "crying", "lost", "heartbreak", "depressed", "heavy", "gloom", "melancholy",
    "blue", "down", "miserable", "sorrow", "wistful", "bittersweet", "empty", "bored", "tired",
    "exhausted", "college", "classes", "homework", "exam", "stress", "alone", "miss", "grieving",
  ],
  fear: [
    "dark", "scary", "fear", "tense", "thriller", "mystery", "danger", "haunted", "spooky",
    "creepy", "monsters", "horror", "nightmare", "chilling", "blood", "suspense", "dread", "afraid",
    "terrified", "anxious", "paranoid", "unsettling", "eerie", "ghost", "demon", "murder",
  ],
  hopeful: [
    "hope", "warm", "uplifting", "kind", "gentle", "funny", "happy", "comfort", "joy",
    "peace", "healing", "sweet", "light", "bright", "cheerful", "cozy", "wholesome", "inspiring",
    "optimistic", "heartwarming", "delightful", "excited", "love", "loving", "chill", "chilling",
    "free", "relax", "relaxing", "vacation", "weekend", "smile", "laugh", "fun", "adventure",
  ],
  angry: [
    "angry", "rage", "revenge", "furious", "betrayal", "violent", "fight", "war",
    "action", "chaos", "destruction", "explosive", "rebellion", "bloodthirst", "mad", "frustrated",
    "vengeance", "hate", "bitter", "annoyed", "pissed", "strike",
  ],
};

type ClassifierResult = Array<{ label: string; score: number }>;

let classifierPromise: Promise<(text: string) => Promise<ClassifierResult>> | null = null;

async function loadClassifier() {
  if (!classifierPromise) {
    classifierPromise = (async () => {
      const { pipeline } = await import("@huggingface/transformers");
      const classifier = await pipeline("text-classification", EMOTION_MODEL_ID, {
        dtype: "q8",
      });
      return async (text: string) => {
        const raw = await classifier(text, { top_k: 6 });
        return (Array.isArray(raw?.[0]) ? raw[0] : raw) as ClassifierResult;
      };
    })();
  }
  return classifierPromise;
}

function analyzeWithLexicon(text: string): EmotionSignal {
  const normalized = text.toLowerCase();
  const words = normalized.split(/\W+/).filter(Boolean);

  const scores = Object.entries(EMOTION_LEXICON).map(([emotion, vocabulary]) => {
    let score = 0;
    for (const word of words) {
      if (vocabulary.includes(word)) score += 2;
      for (const term of vocabulary) {
        if (term.length >= 4 && (word.includes(term) || term.includes(word))) score += 1;
      }
    }
    for (const term of vocabulary) {
      if (term.length >= 4 && normalized.includes(term)) score += 1.5;
    }
    return { emotion, score };
  });

  scores.sort((a, b) => b.score - a.score);
  const best = scores[0];
  if (!best?.score) return { primary_emotion: "neutral", intensity: 0.5 };
  return {
    primary_emotion: best.emotion,
    intensity: Math.min(1, 0.45 + best.score * 0.08),
  };
}

function mapModelOutput(results: ClassifierResult): EmotionSignal {
  const sorted = [...results].sort((a, b) => b.score - a.score);
  const top = sorted[0];
  if (!top) return { primary_emotion: "neutral", intensity: 0.5 };

  const label = top.label.toLowerCase();
  const primary = MODEL_LABEL_TO_FEELNIMA[label] ?? "neutral";
  return {
    primary_emotion: primary,
    intensity: Math.min(1, Math.max(0.35, top.score)),
  };
}

export function useEmotion() {
  const [loading, setLoading] = useState(true);
  const [loadProgress, setLoadProgress] = useState(0);
  const [isModelLoaded, setIsModelLoaded] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const classifierRef = useRef<((text: string) => Promise<ClassifierResult>) | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function warmModel() {
      setLoading(true);
      setLoadProgress(10);
      try {
        setLoadProgress(35);
        const classifier = await loadClassifier();
        if (cancelled) return;

        classifierRef.current = classifier;
        setLoadProgress(70);

        // Warm-up inference so first user request is fast
        await classifier("warm up");
        if (cancelled) return;

        setLoadProgress(100);
        setIsModelLoaded(true);
        setLoadError(null);
      } catch (err) {
        if (cancelled) return;
        console.warn("Client emotion model failed to load; using lexicon fallback.", err);
        setLoadError(err instanceof Error ? err.message : "Model load failed");
        setIsModelLoaded(true);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void warmModel();
    return () => {
      cancelled = true;
    };
  }, []);

  const analyzeText = useCallback(async (text: string): Promise<EmotionSignal> => {
    const trimmed = text.trim();
    if (!trimmed) return { primary_emotion: "neutral", intensity: 0.5 };

    if (classifierRef.current) {
      try {
        const results = await classifierRef.current(trimmed);
        return mapModelOutput(results);
      } catch (err) {
        console.warn("Client emotion inference failed; using lexicon fallback.", err);
      }
    }

    return analyzeWithLexicon(trimmed);
  }, []);

  return {
    analyzeText,
    ready: isModelLoaded,
    loading,
    loadProgress,
    loadError,
    modelName: "FeelNima-Local-v1.4 (DistilBERT/ONNX)",
  };
}
