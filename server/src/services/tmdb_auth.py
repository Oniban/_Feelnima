"""TMDB HTTP authentication helpers.

TMDB exposes two credentials in the API settings page:

* **API Key (v3)** — short string (~32 chars). Send as ``?api_key=...`` query param.
* **API Read Access Token (v4)** — JWT (starts with ``eyJ``). Send as
  ``Authorization: Bearer ...`` header.

Both work against ``api.tmdb.org/3/...`` endpoints. Using the wrong scheme
returns **401** for every request.

See https://developer.themoviedb.org/docs/authentication
"""


def tmdb_auth_for_request(credential: str) -> tuple[dict[str, str], dict[str, str]]:
    """Return ``(headers, query_params)`` to attach to a TMDB HTTP request."""
    credential = credential.strip()
    if not credential:
        return {}, {}
    if credential.startswith("eyJ"):
        return {"Authorization": f"Bearer {credential}"}, {}
    return {}, {"api_key": credential}


def tmdb_credential_hint() -> str:
    return (
        "Check TMDB_API_READ_ACCESS_TOKEN (or TMDB_API_KEY): use the v4 read "
        "access token (JWT starting with eyJ) or the v3 API key (short string), "
        "not both mixed up."
    )
