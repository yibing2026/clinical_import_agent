"""Structured logging setup."""

from __future__ import annotations

import logging
import sys

from clinical_import_agent.config import get_settings


def setup_logging() -> None:
    """Configure root logger with structured output.

    In production you might swap this for JSON-structured logging.
    """
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    fmt = (
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(fmt, datefmt="%Y-%m-%d %H:%M:%S"))

    root = logging.getLogger("clinical_import_agent")
    root.setLevel(level)
    for h in root.handlers[:]:
        h.close()
    root.handlers.clear()
    root.addHandler(handler)
    root.propagate = False


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the clinical_import_agent namespace.

    Avoids double-prefixing: if *name* already starts with the namespace
    (e.g. from ``__name__``), it is used as-is.
    """
    if not name.startswith("clinical_import_agent"):
        name = f"clinical_import_agent.{name}"
    return logging.getLogger(name)
