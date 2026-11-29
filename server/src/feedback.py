"""Thumbs up/down feedback, fed back into ranking.

Votes are aggregated per (emotion, movie): "people feeling melancholic liked
this one". At serve time each net vote moves a movie up (or down) the
LLM-reranked list (roughly; see POSITIONS_PER_VOTE), capped so a few votes can't bury the model's ordering.

ponytail: global per-emotion counters, no per-user personalisation. Upgrade
path is logging (query, shown, clicked/voted) and training a learned reranker.
"""
from __future__ import annotations

import asyncio

from src.cache import CacheBackend

SCORE_TTL_SECONDS = 90 * 86400
VOTE_LOCK_TTL_SECONDS = 30 * 86400
MAX_NET_VOTES = 5
POSITIONS_PER_VOTE = 1.5  # >1 so one net vote actually passes the neighbour instead of tying it


def _score_key(emotion: str, tmdb_id: int) -> str:
    return f"feedback:score:{emotion}:{tmdb_id}"


async def record_vote(cache: CacheBackend, client_id: str, emotion: str, tmdb_id: int, vote: int) -> bool:
    """Count one vote per client per (emotion, movie); returns False for a repeat vote."""
    lock = f"feedback:voted:{client_id}:{emotion}:{tmdb_id}"
    if not await cache.set_if_absent(lock, str(vote), VOTE_LOCK_TTL_SECONDS):
        return False
    await cache.incr(_score_key(emotion, tmdb_id), vote, SCORE_TTL_SECONDS)
    return True


async def apply_feedback(cache: CacheBackend, emotion: str, movies: list[dict]) -> list[dict]:
    """Re-order movies (dicts with tmdb_id) by their current list position minus net votes."""
    raw = await asyncio.gather(*(cache.get(_score_key(emotion, m["tmdb_id"])) for m in movies))

    def net_votes(value: str | None) -> int:
        try:
            return max(-MAX_NET_VOTES, min(MAX_NET_VOTES, int(value or 0)))
        except ValueError:
            return 0

    # sorted() is stable, so movies with equal adjusted positions keep the LLM's order.
    order = sorted(range(len(movies)), key=lambda i: i - POSITIONS_PER_VOTE * net_votes(raw[i]))
    return [movies[i] for i in order]
