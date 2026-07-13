"""Centralized error handling.

Design goal: every failure mode in the pipeline (Gemini down, Qdrant down,
TMDB down, rate limit exceeded, bad input) should result in:
  1. A well-formed HTTP response with the *correct* status code.
  2. A user-facing message that never leaks internals (stack traces, upstream
     error bodies, connection strings, API keys, etc.).
  3. A detailed server-side log (with request id + full traceback) so the
     on-call engineer can actually debug it.

Route handlers and services should raise one of the `AppError` subclasses
below instead of letting raw exceptions (httpx.HTTPStatusError, Qdrant's
ResponseHandlingException, etc.) propagate to the client.
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src.logging_config import get_logger, get_request_id

logger = get_logger(__name__)


class AppError(Exception):
    """Base class for all application errors that should be turned into a
    clean HTTP response. Anything else (a bare `Exception`) is treated as an
    unexpected bug and mapped to a generic 500 by the catch-all handler.
    """

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    public_message: str = "Something went wrong. Please try again."

    def __init__(self, public_message: Optional[str] = None, *, log_message: Optional[str] = None):
        self.public_message = public_message or self.public_message
        # log_message can carry internal detail (e.g. the upstream status code)
        # that is fine to log but not fine to return to the client.
        self.log_message = log_message or self.public_message
        super().__init__(self.log_message)


class UpstreamServiceError(AppError):
    """A downstream dependency (Gemini, TMDB, Qdrant) failed or timed out."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    public_message = "One of our upstream services is temporarily unavailable. Please try again shortly."


class VectorDBUnavailableError(UpstreamServiceError):
    public_message = "Search is temporarily unavailable. Please try again shortly."


class NoResultsError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    public_message = "We couldn't find any movies matching that request."


class RateLimitExceededError(AppError):
    """Raised by the rate limiter. `retry_after` (seconds) is surfaced as a
    `Retry-After` response header so well-behaved clients back off correctly."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    public_message = "You're sending requests too quickly. Please slow down and try again."

    def __init__(self, public_message: Optional[str] = None, *, retry_after: float = 1.0, log_message: Optional[str] = None):
        super().__init__(public_message, log_message=log_message)
        self.retry_after = max(0, round(retry_after))


def _error_payload(message: str, request_id: str, extra: Optional[dict[str, Any]] = None) -> dict:
    payload = {"error": message, "request_id": request_id}
    if extra:
        payload.update(extra)
    return payload


def register_exception_handlers(app: FastAPI) -> None:
    """Wire up every handler in one place so main.py stays declarative."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        request_id = get_request_id()
        log_fn = logger.warning if exc.status_code < 500 else logger.error
        log_fn(
            "%s on %s %s -> %s (%s)",
            exc.__class__.__name__,
            request.method,
            request.url.path,
            exc.status_code,
            exc.log_message,
        )
        headers = {}
        if isinstance(exc, RateLimitExceededError):
            headers["Retry-After"] = str(exc.retry_after)
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.public_message, request_id),
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Pydantic validation errors are safe to summarize (they only describe
        # which client-supplied field was malformed) but we still avoid
        # dumping the raw pydantic error internals verbatim.
        request_id = get_request_id()
        fields = sorted({".".join(str(p) for p in err["loc"] if p != "body") for err in exc.errors()})
        logger.info("Validation error on %s %s: fields=%s", request.method, request.url.path, fields)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_payload(
                "Your request was missing or had invalid fields.",
                request_id,
                extra={"invalid_fields": fields},
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = get_request_id()
        logger.exception(
            "Unhandled exception on %s %s: %s", request.method, request.url.path, exc
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                "An unexpected error occurred. Our team has been notified.",
                request_id,
            ),
        )
