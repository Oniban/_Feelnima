"""Centralized logging configuration.

Production services should never rely on `print()` (as the original
ingestion script did) because print statements can't be filtered by
level, routed to a log aggregator, or correlated with a specific request.

This module gives every part of the codebase:
  * one consistent log line format (timestamp, level, logger name, request id, message)
  * a per-request correlation id (via contextvars) so that all log lines emitted
    while handling a single HTTP request can be grepped/joined together
  * a single place to flip the log level or format (e.g. to JSON) for production
"""
from __future__ import annotations

import contextvars
import logging
import sys
import uuid

# Holds the current request's correlation id for the lifetime of that request/task.
# contextvars (not a global variable) are used because they are async-task-safe:
# each concurrent request handled by FastAPI gets its own isolated value.
_request_id_ctx_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default="-"
)


def new_request_id() -> str:
    """Generate a short, log-friendly correlation id for one incoming request."""
    return uuid.uuid4().hex[:12]


def set_request_id(request_id: str) -> contextvars.Token:
    return _request_id_ctx_var.set(request_id)


def reset_request_id(token: contextvars.Token) -> None:
    _request_id_ctx_var.reset(token)


def get_request_id() -> str:
    return _request_id_ctx_var.get()


class _RequestIdFilter(logging.Filter):
    """Injects the current request id into every log record so it can appear
    in the format string via %(request_id)s, without every call site having
    to pass it explicitly."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        return True


_configured = False


def setup_logging(level: str = "INFO") -> None:
    """Idempotently configure root logging. Safe to call multiple times
    (e.g. once at import time and once explicitly at app startup)."""
    global _configured
    if _configured:
        return

    handler = logging.StreamHandler(stream=sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s %(levelname)-8s [%(request_id)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
    )
    handler.addFilter(_RequestIdFilter())

    root = logging.getLogger()
    root.setLevel(level.upper())
    root.handlers = [handler]

    # These libraries are noisy at INFO/DEBUG; keep them at WARNING unless
    # someone explicitly asks for DEBUG across the board.
    if level.upper() != "DEBUG":
        for noisy in ("httpx", "httpcore", "qdrant_client"):
            logging.getLogger(noisy).setLevel(logging.WARNING)

    _configured = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
