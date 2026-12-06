"""Logging configuration helpers."""

from __future__ import annotations

import logging
import os

DEFAULT_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


def configure_logging(level: str | int | None = None) -> None:
    """Configure application logging with an environment-aware default level."""
    resolved_level = level or os.getenv("STEAM_RECOMMENDER_LOG_LEVEL", "INFO")
    logging.basicConfig(level=resolved_level, format=DEFAULT_LOG_FORMAT, force=True)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger without modifying global logging state."""
    return logging.getLogger(name)
