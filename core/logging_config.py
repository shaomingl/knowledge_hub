"""
Knowledge Hub — Centralized Logging Configuration

All modules should use this config instead of calling logging.basicConfig directly.
"""

import logging
import os
import sys


def setup_logging(
    level: str | None = None,
    fmt: str | None = None,
) -> None:
    """Configure root logger with structured format.

    Called once at application startup. Individual modules get loggers via
    ``logging.getLogger(__name__)`` and inherit this configuration.

    Args:
        level: Log level name (DEBUG/INFO/WARNING/ERROR). Defaults to LOG_LEVEL
               env var or "INFO".
        fmt: Custom format string. Defaults to timestamped structured format.
    """
    if level is None:
        level = os.getenv("LOG_LEVEL", "INFO")

    if fmt is None:
        fmt = (
            "%(asctime)s [%(levelname)-7s] %(name)s: %(message)s"
        )

    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format=fmt,
        stream=sys.stdout,
    )

    # Quiet noisy third-party loggers
    for noisy in ("httpx", "httpcore", "urllib3", "chromadb", "sentence_transformers"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    logging.getLogger(__name__).info(f"Logging initialized at level={level}")
