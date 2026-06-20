# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Centralised logging bootstrap for aia."""

import logging
import logging.handlers
import os
from pathlib import Path


def suppress_stderr_logging() -> None:
    """Remove stderr StreamHandlers from the aia root logger.

    Call this before entering interactive/TUI mode so raw log lines
    don't bleed onto the screen.  File handlers (if any) are preserved.
    """
    root = logging.getLogger("aia")
    root.handlers = [
        h
        for h in root.handlers
        if isinstance(h, logging.FileHandler) or not isinstance(h, logging.StreamHandler)
    ]


def get_logger(name: str) -> logging.Logger:
    """Return a child logger of the 'aia' root logger.

    Attaches a NullHandler so library code never emits output by default
    (PEP 3175). Actual output is configured once at CLI entry via setup_logging().
    """
    logger = logging.getLogger(f"aia.{name}")
    logger.addHandler(logging.NullHandler())
    return logger


_DEFAULT_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
_DEFAULT_DATEFMT = "%Y-%m-%dT%H:%M:%S"


def setup_logging(
    level: str | None = None,
    log_file: str | None = None,
    log_format: str | None = None,
) -> None:
    """Configure the 'aia' root logger for a CLI session.

    Priority (highest to lowest):
      1. Explicit arguments (passed from config file values)
      2. AIA_LOG_LEVEL / AIA_LOG_FILE / AIA_LOG_FORMAT environment variables
      3. Default: WARNING, no file, standard format

    Safe to call more than once — duplicate handlers are not added.
    """
    if level is None:
        level = os.environ.get("AIA_LOG_LEVEL", "WARNING").upper()
    if log_file is None:
        log_file = os.environ.get("AIA_LOG_FILE")
    if log_format is None:
        log_format = os.environ.get("AIA_LOG_FORMAT", _DEFAULT_FORMAT)

    numeric_level = getattr(logging, level, logging.WARNING)

    root = logging.getLogger("aia")
    root.setLevel(numeric_level)

    # Avoid duplicate handlers if called more than once (e.g. in tests)
    if root.handlers:
        return

    fmt = logging.Formatter(log_format, datefmt=_DEFAULT_DATEFMT)

    if not log_file:
        stderr_handler = logging.StreamHandler()
        stderr_handler.setFormatter(fmt)
        root.addHandler(stderr_handler)

    # Route all Python warnings through the logging system.
    # The py.warnings logger is isolated (no propagation to root / stderr).
    import warnings

    logging.captureWarnings(True)
    py_warn = logging.getLogger("py.warnings")
    py_warn.propagate = False
    if not py_warn.handlers:
        py_warn.addHandler(logging.NullHandler())

    file_handler: logging.handlers.RotatingFileHandler | None = None
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            log_path, maxBytes=10 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(fmt)
        root.addHandler(file_handler)
        # Warnings go to the log file but never to stderr.
        py_warn.addHandler(file_handler)
        warnings.filterwarnings("always")

    # Suppress noisy third-party loggers that would otherwise bleed to stderr
    for noisy in (
        "langgraph",
        "langchain",
        "langchain_core",
        "langchain_google_genai",
        "langchain_openai",
        "langchain_anthropic",
        "langchain_ollama",
        "httpx",
        "httpcore",
        "urllib3",
        "google",
    ):
        logging.getLogger(noisy).setLevel(logging.ERROR)
