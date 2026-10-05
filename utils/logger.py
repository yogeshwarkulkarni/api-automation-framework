"""Framework logging.

All framework loggers live under the ``apitf`` namespace. Records propagate to the
root logger, so pytest captures them per test (and pytest-html shows them for
failures). Each process (including every xdist worker) also writes its own file in
logs/, which keeps parallel runs from interleaving lines in one file.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

ROOT_LOGGER_NAME = "apitf"
LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
_FORMAT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"
_configured = False


def _configure(level: str) -> None:
    global _configured
    root = logging.getLogger(ROOT_LOGGER_NAME)
    root.setLevel(level)
    LOG_DIR.mkdir(exist_ok=True)
    worker = os.getenv("PYTEST_XDIST_WORKER", "main")
    handler = logging.FileHandler(LOG_DIR / f"api_{worker}.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter(_FORMAT))
    root.addHandler(handler)
    _configured = True


def get_logger(name: str, level: str | None = None) -> logging.Logger:
    if not _configured:
        _configure(level or os.getenv("LOG_LEVEL", "INFO").upper())
    return logging.getLogger(f"{ROOT_LOGGER_NAME}.{name}")
