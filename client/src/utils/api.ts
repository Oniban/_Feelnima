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
  rate_limited_until?: number | null;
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

export async function fetchRecommendations(input: {
  query: string;
  emotion_signal: EmotionSignal;
  target_genre?: string;
}) {
  const response = await fetch("/api/recommend", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });

  if (!response.ok) {
    let errorText = "Recommendation request failed";
    try {
      const data = await response.json();
      if (data && data.error) {
        errorText = data.error;
      }
    } catch {
      errorText = await response.text();
    }

    const retryHeader = response.headers.get("retry-after");
    const retryAfter = retryHeader ? parseInt(retryHeader, 10) : undefined;
    const lowerMsg = errorText.toLowerCase();

    const isRateLimit =
      response.status === 429 ||
      lowerMsg.includes("rate limit") ||
      lowerMsg.includes("too quickly") ||
      lowerMsg.includes("quota") ||
      lowerMsg.includes("gemini");

    throw new ApiError(errorText || "Recommendation request failed", response.status, isRateLimit, retryAfter);
  }

  return response.json() as Promise<RecommendationResponse>;
}

// Built-in Client-Side Local Movie Corpus for Normal Mode
const LOCAL_MOVIE_DATABASE: Array<MovieRecommendation & { target_emotions: string[] }> = [
  {
    tmdb_id: 157336,
    title: "Interstellar",
    overview: "The adventures of a group of explorers who make use of a newly discovered wormhole to surpass the limitations on human space travel and conquer the vast distances involved in an interstellar voyage.",
    genres: ["Adventure", "Drama", "Science Fiction"],
    poster_path: "/gEU2QniE6E77NI6lCU6MxlNBvIx.jpg",
    tagline: "Mankind was born on Earth. It was never meant to die here.",
    vote_average: 8.4,
    release_date: "2014-11-05",
    target_emotions: ["melancholic", "hopeful", "neutral"],
    vibe_match_reason: "Matches your deep reflective mood with cosmic scope and profound emotional resonance.",
  },
  {
    tmdb_id: 27205,
    title: "Inception",
    overview: "Cobb, a skilled thief who steals valuable secrets from deep within the subconscious during the dream state, is offered a chance to have his criminal history erased as payment for the implantation of another person's idea into their subconscious.",
    genres: ["Action", "Science Fiction", "Adventure"],
    poster_path: "/oYuLE1h2CVCdIFvDStgtEchP1Z.jpg",
    tagline: "Your mind is the scene of the crime.",
    vote_average: 8.4,
    release_date: "2010-07-15",
    target_emotions: ["fear", "angry", "hopeful"],
    vibe_match_reason: "High-octane mental puzzle perfect for intense and analytical emotional focus.",
  },
  {
    tmdb_id: 550,
    title: "Fight Club",
    overview: "A ticking-time-bomb insomniac and a slippery soap salesman channel primal male aggression into a shocking new form of therapy. Their concept catches on, with underground 'fight clubs' forming in every town, until an eccentric gets in the way and ignites an out-of-control spiral toward oblivion.",
    genres: ["Drama", "Thriller"],
    poster_path: "/pB8O2WwL_U72w0509659b85c18c.jpg",
    tagline: "Mischief. Mayhem. Soap.",
    vote_average: 8.4,
    release_date: "1999-10-15",
    target_emotions: ["angry", "fear"],
    vibe_match_reason: "Channels raw frustration and cathartic energy with razor-sharp dark satire.",
  },
  {
    tmdb_id: 129,
    title: "Spirited Away",
    overview: "A young girl, Chihiro, becomes trapped in a strange new world of spirits. When her parents undergo a mysterious transformation, she must call upon the courage she never knew she had to free her family.",
    genres: ["Animation", "Family", "Fantasy"],
    poster_path: "/39wmItxPhA27AOiYyUjmijWwsM5.jpg",
    tagline: "The tunnel led to a world beyond imagination.",
    vote_average: 8.5,
    release_date: "2001-07-20",
    target_emotions: ["hopeful", "melancholic"],
    vibe_match_reason: "Comforting, magical storytelling that soothes melancholic thoughts and ignites wonder.",
  },
  {
    tmdb_id: 372058,
    title: "Your Name.",
    overview: "High schoolers Mitsuha and Taki are complete strangers living separate lives. But when Mitsuha makes a wish to leave her mountain town for the bustling city of Tokyo, they become strangely connected.",
    genres: ["Animation", "Romance", "Drama"],
    poster_path: "/q715Ki13hsvYrz2bOpXCGjh1WSt.jpg",
    tagline: "I'm looking for you, whom I have never met.",
    vote_average: 8.5,
    release_date: "2016-08-26",
    target_emotions: ["melancholic", "hopeful"],
    vibe_match_reason: "Bittersweet and emotionally electric romance that captures profound longing.",
  },
  {
    tmdb_id: 694,
    title: "The Shining",
    overview: "Jack Torrance accepts a caretaker position at the Overlook Hotel, where he, along with his wife Wendy and their son Danny, must live isolated from the rest of the world during the winter.",
    genres: ["Horror", "Thriller"],
    poster_path: "/xF122cOSl2IrMo7sT4x530wG66n.jpg",
    tagline: "All work and no play makes Jack a dull boy.",
    vote_average: 8.2,
    release_date: "1980-05-23",
    target_emotions: ["fear", "angry"],
    vibe_match_reason: "Masterclass in psychological tension and claustrophobic dread.",
  },
  {
    tmdb_id: 19995,
    title: "Avatar",
    overview: "In the 22nd century, a paraplegic Marine is dispatched to the moon Pandora on a unique mission, but becomes torn between following orders and protecting an alien civilization.",
    genres: ["Action", "Adventure", "Fantasy", "Science Fiction"],
    poster_path: "/kyeqWdyUXW608qlYkRqosgbbJyK.jpg",
    tagline: "Enter the World of Pandora.",
    vote_average: 7.6,
    release_date: "2009-12-15",
    target_emotions: ["hopeful", "neutral"],
    vibe_match_reason: "Visually expansive world-building that elevates spirits and sparks imagination.",
  },
  {
    tmdb_id: 496243,
    title: "Parasite",
    overview: "All unemployed, Ki-taek's family takes peculiar interest in the wealthy and glamorous Parks for their livelihood until they get entangled in an unexpected incident.",
    genres: ["Comedy", "Thriller", "Drama"],
    poster_path: "/7G2V1vGj3n9i725c46497f1f.jpg",
    tagline: "Act like you own the place.",
    vote_average: 8.5,
    release_date: "2019-05-30",
    target_emotions: ["angry", "fear", "neutral"],
    vibe_match_reason: "Sharp socio-political suspense with unexpected twists matching intense moods.",
  },
  {
    tmdb_id: 597,
    title: "Titanic",
    overview: "101-year-old Rose DeWitt Bukater tells the story of her life aboard the Titanic, 84 years later, a young Rose boards the ship with her mother and fiancé.",
    genres: ["Drama", "Romance"],
    poster_path: "/9xjZS2rlVxm8SFx8kFi3YHGn5F.jpg",
    tagline: "Nothing on Earth could come between them.",
    vote_average: 7.9,
    release_date: "1997-11-18",
    target_emotions: ["melancholic", "hopeful"],
    vibe_match_reason: "Epic sweep of tragedy, romance, and enduring emotional triumph.",
  },
  {
    tmdb_id: 105,
    title: "Back to the Future",
    overview: "Eighties teenager Marty McFly is accidentally sent back in time to 1955 in a time-traveling DeLorean invented by his close friend, the eccentric scientist Doc Brown.",
    genres: ["Adventure", "Comedy", "Science Fiction"],
    poster_path: "/fN13NmRB8XxSuKuLzWszwKCj88f.jpg",
    tagline: "He was never in time for his classes... He wasn't in time for his dinner... Then one day he was in the wrong time altogether.",
    vote_average: 8.3,
    release_date: "1985-07-03",
    target_emotions: ["hopeful", "neutral"],
    vibe_match_reason: "Pure nostalgic comfort and energetic fun to lift your spirits immediately.",
  },
  {
    tmdb_id: 155,
    title: "The Dark Knight",
    overview: "Batman raises the stakes in his war on crime. With the help of Lt. Jim Gordon and District Attorney Harvey Dent, Batman sets out to dismantle the remaining criminal organizations that plague the streets.",
    genres: ["Action", "Crime", "Drama", "Thriller"],
    poster_path: "/qJ2tW6WMUDux911r6m7haRef0WH.jpg",
    tagline: "Welcome to a world without rules.",
    vote_average: 8.5,
    release_date: "2008-07-16",
    target_emotions: ["angry", "fear"],
    vibe_match_reason: "Gritty, chaotic adrenaline rush perfect for intense, vengeful, or dark moods.",
  },
  {
    tmdb_id: 348,
    title: "Alien",
    overview: "During its return voyage, the commercial starship Nostromo intercepts a distress signal from a distant planet. When the crew investigates, they discover a deadly creature.",
    genres: ["Horror", "Science Fiction"],
    poster_path: "/vfrQk5IPloGg1v9Rzbh2EgrmVex.jpg",
    tagline: "In space no one can hear you scream.",
    vote_average: 8.1,
    release_date: "1979-05-25",
    target_emotions: ["fear"],
    vibe_match_reason: "Claustrophobic sci-fi horror ideal for eerie, tense, and atmospheric thrill.",
  },
  {
    tmdb_id: 313369,
    title: "La La Land",
    overview: "Mia, an aspiring actress, serves lattes to movie stars in between auditions and Sebastian, a dedicated jazz musician, plays in dingy bars. As success mounts they are faced with decisions that fray the fragile fabric of their love affair.",
    genres: ["Comedy", "Drama", "Music", "Romance"],
    poster_path: "/uDO8hOShvTfh2x8G9yoM9jFhM2.jpg",
    tagline: "Here's to the fools who dream.",
    vote_average: 7.9,
    release_date: "2016-12-01",
    target_emotions: ["melancholic", "hopeful"],
    vibe_match_reason: "Vibrant musical passion filled with bittersweet romantic longing.",
  },
  {
    tmdb_id: 244786,
    title: "Whiplash",
    overview: "Under the direction of a ruthless instructor, a talented young drummer will stop at nothing to achieve greatness, even if it means compromising his sanity.",
    genres: ["Drama", "Music"],
    poster_path: "/7fn624j5lj3xTmeOfFi3VyODm7j.jpg",
    tagline: "The road to greatness can take you to the edge.",
    vote_average: 8.4,
    release_date: "2014-10-10",
    target_emotions: ["angry", "hopeful"],
    vibe_match_reason: "Relentless obsession and raw perfectionism matching high intensity emotion.",
  },
];

export async function fetchNormalModeRecommendations(input: {
  query: string;
  emotion_signal: EmotionSignal;
  target_genre?: string;
}): Promise<RecommendationResponse> {
  // Simulate 300ms local inference delay
  await new Promise((resolve) => setTimeout(resolve, 300));

  const emotion = input.emotion_signal.primary_emotion || "neutral";
  const genreFilter = input.target_genre?.toLowerCase();
  const queryWords = input.query
    .toLowerCase()
    .split(/\W+/)
    .filter((w) => w.length >= 3);

  // Filter out movies by genre if a genre is specified
  let candidateCorpus = LOCAL_MOVIE_DATABASE;
  if (genreFilter) {
    const genreFiltered = LOCAL_MOVIE_DATABASE.filter((movie) =>
      movie.genres.some((g) => g.toLowerCase().includes(genreFilter)),
    );
    if (genreFiltered.length > 0) {
      candidateCorpus = genreFiltered;
    }
  }

  // Calculate dynamic relevance score for each candidate movie
  const scored = candidateCorpus.map((movie) => {
    let score = 0;

    // 1. Emotion signal matching
    if (movie.target_emotions.includes(emotion)) {
      score += 25;
    } else if (emotion === "neutral") {
      score += 10;
    }

    // 2. Keyword relevance matching across fields
    const titleLower = movie.title.toLowerCase();
    const overviewLower = movie.overview.toLowerCase();
    const taglineLower = movie.tagline.toLowerCase();
    const genresLower = movie.genres.join(" ").toLowerCase();

    for (const word of queryWords) {
      if (titleLower.includes(word)) score += 12;
      if (overviewLower.includes(word)) score += 6;
      if (taglineLower.includes(word)) score += 5;
      if (genresLower.includes(word)) score += 8;
    }

    // 3. Rating weight
    score += (movie.vote_average || 0) * 1.5;

    return { movie, score };
  });

  // Sort by calculated score descending
  scored.sort((a, b) => b.score - a.score);

  const results = scored.map((s) => s.movie);

  return {
    synthesized_query: `[Local ML Engine] Filtered & scored corpus for emotion: ${emotion.toUpperCase()} (Intensity: ${input.emotion_signal.intensity.toFixed(2)}) ${input.target_genre ? `| Genre: ${input.target_genre}` : ""}`,
    detected_emotion: input.emotion_signal,
    results,
  };
}

