import { LOCAL_MOVIE_DATABASE, LocalMovie } from "./localMovieCorpus";

export interface EmotionSignal {
  primary_emotion: string;
  intensity: number;
}

export interface MovieRecommendation {
  tmdb_id: number;
  title: string;
  overview: string;
  genres: string[];
  poster_path?: string | null;
  tagline: string;
  vote_average?: number | null;
  release_date: string;
  vibe_match_reason?: string | null;
  imdb_id?: string | null;
}

export interface RecommendationResponse {
  synthesized_query: string;
  detected_emotion: EmotionSignal;
  results: MovieRecommendation[];
}

export interface ApiStatus {
  gemini_available: boolean;
  is_rate_limited: boolean;
  gemini_retry_after?: number | null;
  global_rag_retry_after?: number | null;
  gemini_configured: boolean;
  qdrant_configured: boolean;
  tmdb_configured: boolean;
}

export class ApiError extends Error {
  status: number;
  isRateLimit: boolean;
  retryAfter?: number;

  constructor(message: string, status: number, isRateLimit = false, retryAfter?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.isRateLimit = isRateLimit;
    this.retryAfter = retryAfter;
  }
}

export async function checkApiStatus(): Promise<ApiStatus> {
  try {
    const response = await fetch("/api/status", { cache: "no-store" });
    if (!response.ok) {
      if (response.status === 429) {
        return {
          gemini_available: false,
          is_rate_limited: true,
          gemini_configured: true,
          qdrant_configured: true,
          tmdb_configured: true,
        };
      }
      return {
        gemini_available: false,
        is_rate_limited: false,
        gemini_configured: false,
        qdrant_configured: false,
        tmdb_configured: false,
      };
    }
    return await response.json();
  } catch {
    return {
      gemini_available: false,
      is_rate_limited: false,
      gemini_configured: false,
      qdrant_configured: false,
      tmdb_configured: false,
    };
  }
}

async function toApiError(response: Response): Promise<ApiError> {
  let errorText = "Recommendation request failed";
  try {
    const rawText = await response.text();
    try {
      const data = JSON.parse(rawText);
      if (data && data.error) {
        errorText = data.error;
      } else if (data && data.detail) {
        errorText = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      } else if (rawText) {
        errorText = rawText;
      }
    } catch {
      if (rawText) errorText = rawText;
    }
  } catch {
    // ignore read error fallback
  }

  const retryHeader = response.headers.get("retry-after");
  const retryAfter = retryHeader ? parseInt(retryHeader, 10) : undefined;
  const lowerMsg = errorText.toLowerCase();
  const isRateLimit =
    response.status === 429 ||
    lowerMsg.includes("rate limit") ||
    lowerMsg.includes("too quickly") ||
    lowerMsg.includes("quota");

  return new ApiError(errorText, response.status, isRateLimit, retryAfter);
}

export interface StreamHandlers {
  stage?: (data: { stage: string }) => void;
  meta?: (data: { synthesized_query: string; detected_emotion: EmotionSignal }) => void;
  results?: (data: { results: MovieRecommendation[] }) => void;
  reasons?: (data: { reasons: Record<string, string> }) => void;
}

// POST + Server-Sent Events. (EventSource can't POST, so the stream is parsed by hand.)
// Events arrive in order: stage* -> meta -> results -> reasons -> done, or `error`.
// Lines starting with ":" are keepalive comments; they have no `event:` and are skipped.
export async function streamRecommendations(
  input: { query: string; emotion_signal: EmotionSignal; target_genre?: string },
  handlers: StreamHandlers,
): Promise<void> {
  const response = await fetch("/api/recommend/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!response.ok || !response.body) throw await toApiError(response);

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    // The server always ends with `done` or `error`; anything else is a dropped connection.
    if (done) throw new ApiError("The connection closed before results finished loading. Please try again.", 502);
    buffer += value;
    let boundary;
    while ((boundary = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const event = /^event: (.*)$/m.exec(block)?.[1];
      const data = JSON.parse(/^data: (.*)$/m.exec(block)?.[1] ?? "{}");
      if (event === "error") throw new ApiError(data.error, data.status, data.status === 429);
      if (event === "done") return;
      handlers[event as keyof StreamHandlers]?.(data);
    }
  }
}

export async function sendFeedback(input: { tmdb_id: number; emotion: string; vote: 1 | -1 }): Promise<boolean> {
  const response = await fetch("/api/feedback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!response.ok) throw await toApiError(response);
  return (await response.json()).counted;
}

const COMMON_STOP_WORDS = new Set([
  "the", "is", "a", "an", "and", "or", "in", "on", "at", "to", "for", "of", "with",
  "this", "that", "it", "my", "your", "his", "her", "their", "movie", "film", "recommend",
]);

function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .split(/\W+/)
    .filter((word) => word.length >= 2 && !COMMON_STOP_WORDS.has(word));
}

function stringHash(str: string): number {
  let hash = 0;
  for (let i = 0; i < str.length; i++) {
    hash = (hash << 5) - hash + str.charCodeAt(i);
    hash |= 0;
  }
  return Math.abs(hash);
}

function scoreMovie(
  movie: MovieRecommendation & Partial<Pick<LocalMovie, "target_emotions" | "keywords">>,
  emotion: string,
  intensity: number,
  queryWords: Set<string>,
  queryString: string,
): number {
  let score = movie.target_emotions?.includes(emotion) ? 12 * intensity : 0;
  const titleWords = new Set(tokenize(movie.title));
  const keywordWords = new Set(tokenize((movie.keywords ?? []).join(" ")));
  const descriptionWords = new Set(tokenize(`${movie.overview} ${movie.tagline} ${movie.genres.join(" ")}`));

  for (const word of queryWords) {
    if (titleWords.has(word)) score += 20;
    if (keywordWords.has(word)) score += 12;
    if (descriptionWords.has(word)) score += 8;
  }

  const movieSeed = stringHash(queryString + movie.title + movie.tmdb_id) % 10;
  return score + (movie.vote_average ?? 0) + movieSeed * 0.1;
}

// Optional. Without it Normal Mode uses the bundled local corpus. NEXT_PUBLIC_
// values ship to the browser, so only ever put a read-only v3 key here.
const TMDB_API_KEY = process.env.NEXT_PUBLIC_TMDB_API_KEY;

const EMOTION_TO_TMDB_GENRES: Record<string, number[]> = {
  melancholic: [18, 10749], // Drama, Romance
  sadness: [18, 10749],
  hopeful: [35, 16, 10751], // Comedy, Animation, Family
  joy: [35, 16, 10751],
  fear: [27, 9648, 53], // Horror, Mystery, Thriller
  angry: [28, 53, 80], // Action, Thriller, Crime
  neutral: [878, 12, 18], // Sci-Fi, Adventure, Drama
};

const GENRE_NAME_TO_ID: Record<string, number> = {
  action: 28,
  adventure: 12,
  animation: 16,
  comedy: 35,
  crime: 80,
  documentary: 99,
  drama: 18,
  family: 10751,
  fantasy: 14,
  history: 36,
  horror: 27,
  music: 10402,
  mystery: 9648,
  romance: 10749,
  "science fiction": 878,
  "sci-fi": 878,
  thriller: 53,
  war: 10752,
  western: 37,
};

const TMDB_GENRE_ID_TO_NAME: Record<number, string> = {
  28: "Action",
  12: "Adventure",
  16: "Animation",
  35: "Comedy",
  80: "Crime",
  99: "Documentary",
  18: "Drama",
  10751: "Family",
  14: "Fantasy",
  36: "History",
  27: "Horror",
  10402: "Music",
  9648: "Mystery",
  10749: "Romance",
  878: "Science Fiction",
  53: "Thriller",
  10752: "War",
  37: "Western",
};

interface TmdbMovie {
  id: number;
  title: string;
  overview: string;
  genre_ids?: number[];
  poster_path?: string;
  vote_average?: number;
  release_date?: string;
}

async function discoverMovies(genres: string, anime: boolean): Promise<MovieRecommendation[]> {
  if (!TMDB_API_KEY) return [];

  const params = new URLSearchParams({
    api_key: TMDB_API_KEY,
    with_genres: genres,
    sort_by: "popularity.desc",
    "vote_count.gte": "100",
    language: "en-US",
  });
  if (anime) params.set("with_original_language", "ja");

  const pages = await Promise.allSettled([1, 2].map(async (page) => {
    const response = await fetch(`https://api.tmdb.org/3/discover/movie?${params}&page=${page}`, {
      signal: AbortSignal.timeout(4000),
    });
    if (!response.ok) return [];
    const data: { results: TmdbMovie[] } = await response.json();
    return data.results ?? [];
  }));

  return pages.flatMap((page) => page.status === "fulfilled" ? page.value : []).map((movie) => ({
    tmdb_id: movie.id,
    title: movie.title,
    overview: movie.overview || "",
    genres: (movie.genre_ids ?? []).map((id) => TMDB_GENRE_ID_TO_NAME[id]).filter(Boolean),
    poster_path: movie.poster_path ?? null,
    tagline: "",
    vote_average: movie.vote_average ?? null,
    release_date: movie.release_date || "",
  }));
}

export async function fetchNormalModeRecommendations(input: {
  query: string;
  emotion_signal: EmotionSignal;
  target_genre?: string;
}): Promise<RecommendationResponse> {
  const { primary_emotion: emotion, intensity } = input.emotion_signal;
  const selectedGenre = input.target_genre?.toLowerCase();
  const selectedGenreId = selectedGenre ? GENRE_NAME_TO_ID[selectedGenre] : undefined;
  const queryWords = new Set(tokenize(input.query));
  const anime = queryWords.has("anime");
  const queryText = ` ${input.query.toLowerCase().replace(/[^a-z0-9]+/g, " ")} `;
  const genreIds = Object.entries(GENRE_NAME_TO_ID)
    .filter(([genre]) => queryText.includes(` ${genre.replace("-", " ")} `))
    .map(([, id]) => id);
  if (queryWords.has("animated")) genreIds.push(GENRE_NAME_TO_ID.animation);

  const requiredIds = new Set<number>();
  if (selectedGenreId) requiredIds.add(selectedGenreId);
  if (anime) requiredIds.add(GENRE_NAME_TO_ID.animation);
  const genres = requiredIds.size
    ? [...requiredIds].join(",")
    : (genreIds.length ? genreIds : (EMOTION_TO_TMDB_GENRES[emotion] ?? [18])).join("|");

  const matchesGenre = (movie: MovieRecommendation) => {
    const movieGenreIds = movie.genres.map((genre) => GENRE_NAME_TO_ID[genre.toLowerCase()]);
    return requiredIds.size
      ? [...requiredIds].every((id) => movieGenreIds.includes(id))
      : !genreIds.length || genreIds.some((id) => movieGenreIds.includes(id));
  };
  const local = LOCAL_MOVIE_DATABASE.filter((movie) =>
    matchesGenre(movie) && (!anime || movie.keywords.includes("anime")),
  );
  const live = (await discoverMovies(genres, anime)).filter(matchesGenre);
  const candidates = new Map<number, MovieRecommendation & Partial<Pick<LocalMovie, "target_emotions" | "keywords">>>(
    live.map((movie) => [movie.tmdb_id, movie]),
  );
  for (const movie of local) candidates.set(movie.tmdb_id, movie);

  const scored = [...candidates.values()].map((movie) => ({
    movie,
    score: scoreMovie(movie, emotion, intensity, queryWords, input.query),
  }));

  scored.sort((a, b) => b.score - a.score);

  const results = scored.map(({ movie }) => {
    const { target_emotions: _emotions, keywords: _keywords, ...result } = movie;
    return result;
  });

  return {
    synthesized_query: "",
    detected_emotion: input.emotion_signal,
    results,
  };
}
