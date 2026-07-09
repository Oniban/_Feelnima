import httpx

from src.config import Settings


SAMPLE_MOVIES = {
    1: {
        "id": 1,
        "title": "Prisoners",
        "overview": "A tense mystery unfolds after two children go missing and pressure mounts.",
        "genres": [{"name": "Thriller"}, {"name": "Drama"}, {"name": "Mystery"}],
        "poster_path": "/uhviyknTT5cEQXbn6vWIqfM4vGm.jpg",
        "tagline": "Every moment matters.",
        "vote_average": 8.1,
        "release_date": "2013-09-20",
    },
    2: {
        "id": 2,
        "title": "Her",
        "overview": "A lonely writer develops a tender relationship with an operating system.",
        "genres": [{"name": "Romance"}, {"name": "Science Fiction"}, {"name": "Drama"}],
        "poster_path": "/eCOtqtfvn7mxGl6nfmq4b1exJRc.jpg",
        "tagline": "A Spike Jonze love story.",
        "vote_average": 7.9,
        "release_date": "2013-12-18",
    },
    3: {
        "id": 3,
        "title": "Paddington 2",
        "overview": "A warm-hearted adventure about family, kindness, and clearing a friend's name.",
        "genres": [{"name": "Comedy"}, {"name": "Family"}, {"name": "Adventure"}],
        "poster_path": "/1OJ9vkD5xPt3skC6KguyXAgagRZ.jpg",
        "tagline": "It takes many friends to make a home.",
        "vote_average": 7.5,
        "release_date": "2017-11-10",
    },
}


class TMDBClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.base_url = "https://api.themoviedb.org/3"

    async def fetch_movie(self, tmdb_id: int) -> dict | None:
        if not self.settings.tmdb_api_read_access_token:
            return SAMPLE_MOVIES.get(tmdb_id)

        async with httpx.AsyncClient(timeout=12.0) as client:
            response = await client.get(
                f"{self.base_url}/movie/{tmdb_id}",
                headers={"Authorization": f"Bearer {self.settings.tmdb_api_read_access_token}"},
            )
            response.raise_for_status()
            return response.json()

    @staticmethod
    def normalize_movie(raw: dict) -> dict:
        return {
            "tmdb_id": int(raw.get("id", 0)),
            "title": raw.get("title") or raw.get("name") or "Untitled",
            "overview": raw.get("overview") or "",
            "genres": [genre.get("name", "") for genre in raw.get("genres", []) if genre.get("name")],
            "poster_path": raw.get("poster_path"),
            "tagline": raw.get("tagline") or "",
            "vote_average": raw.get("vote_average"),
            "release_date": raw.get("release_date") or "",
        }
