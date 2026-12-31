"""Rotating file logger and thread-safe GUI status queue handler."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from queue import Empty, Queue

from src.utils.config import get_log_level, get_log_path

LOGGER_NAME = "inventory_alerts"
_STATUS_QUEUE: Queue[str] = Queue(maxsize=250)


class StatusQueueHandler(logging.Handler):
    """Thread-safe logging handler pushing short log lines to a Queue for GUI status bars."""

    def __init__(self, target_queue: Queue[str]) -> None:
        super().__init__()
        self._queue = target_queue

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            if self._queue.full():
                try:
                    self._queue.get_nowait()
                except Empty:
                    pass
            self._queue.put_nowait(msg)
        except Exception:
            self.handleError(record)


def get_status_queue() -> Queue[str]:
    """Return the shared thread-safe queue receiving status bar messages."""
    return _STATUS_QUEUE


def setup_logger(log_path: Path | None = None) -> logging.Logger:
    """Configure and return the application rotating file logger + GUI queue handler."""
    logger = logging.getLogger(LOGGER_NAME)
    level = getattr(logging, get_log_level(), logging.INFO)
    logger.setLevel(level)

    if logger.handlers:
        return logger

    target_path = log_path or get_log_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    file_handler = RotatingFileHandler(
        filename=str(target_path),
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    queue_handler = StatusQueueHandler(_STATUS_QUEUE)
    queue_handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logger.addHandler(queue_handler)

    logger.propagate = False
    return logger


def get_logger() -> logging.Logger:
    """Return the configured application logger (initializing it if needed)."""
    logger = logging.getLogger(LOGGER_NAME)
    if not logger.handlers:
        return setup_logger()
    return logger
