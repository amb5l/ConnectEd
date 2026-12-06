from __future__ import annotations

import os
import logging
import logging.handlers
import weakref

from typing  import Self, Protocol
from pathlib import Path

from .data_dir import dataDir
from .defs     import APP_NAME, LOG_FILENAME

# The log file is capped: at this size it is set aside as ``.1`` (the older
# ones move up to ``.2`` and ``.3``, and the oldest is dropped).
LOG_MAX_BYTES = 1024 * 1024
LOG_BACKUPS   = 3


class RelativePathFormatter(logging.Formatter):
    def format(self : Self, record : logging.LogRecord) -> str:
        try:
            record.relpath = os.path.relpath(record.pathname)
        except ValueError:
            record.relpath = record.pathname
        return super().format(record)


class LogViewerProtocol(Protocol):
    _handler : LogViewerHandler

    def appendPlainText(self : Self, text : str) -> None:
        ...


class LogViewerHandler(logging.Handler):
    log_viewer : LogViewerProtocol

    def __init__(self : Self, log_viewer : LogViewerProtocol) -> None:
        super().__init__()
        self.log_viewer = weakref.proxy(log_viewer)
        self.log_viewer._handler = self

    def emit(self : Self, record : logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            self.log_viewer.appendPlainText(msg)
        except (ReferenceError, RuntimeError): # widget is gone
            logger.removeHandler(self)


logger = logging.getLogger(APP_NAME)
logger.setLevel(logging.DEBUG)

formatter = RelativePathFormatter(
    "%(asctime)s: %(relpath)50s: %(funcName)24s(): %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

console_handler = logging.StreamHandler()
console_handler.setLevel(logging.WARNING)
console_handler.setFormatter(formatter)

logger.addHandler(console_handler)


class LogFileHandler(logging.handlers.RotatingFileHandler):
    """A capped log file that keeps logging when it cannot be rotated."""

    def doRollover(self : Self) -> None:
        # On Windows a file that another running copy of the app has open
        # cannot be renamed. Then this copy carries on in the same file, and
        # tries again at the next record.
        try:
            super().doRollover()
        except OSError:
            if self.stream is None:
                self.stream = self._open()


_file_handler : LogFileHandler | None = None


def logPath() -> Path:
    """The log file, in the per-user data directory."""
    return dataDir() / LOG_FILENAME


def startFileLog(debug : bool = False) -> Path | None:
    """Start logging to the log file, and return its path.

    ``main()`` calls this, so that importing the app (from a test, or from
    another program) writes no file. Records are kept from INFO up, or from
    DEBUG up if ``debug``. Returns None, after a warning, if the file cannot
    be opened: the app runs without it.
    """
    global _file_handler
    stopFileLog()
    path = logPath()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = LogFileHandler(
            path,
            maxBytes    = LOG_MAX_BYTES,
            backupCount = LOG_BACKUPS,
            encoding    = "utf-8",
        )
    except OSError as e:
        logger.warning(f"No log file: cannot open {path}: {e}")
        return None
    handler.setLevel(logging.DEBUG if debug else logging.INFO)
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    _file_handler = handler
    return path


def stopFileLog() -> None:
    """Stop logging to the log file, and close it."""
    global _file_handler
    if _file_handler is not None:
        logger.removeHandler(_file_handler)
        _file_handler.close()
        _file_handler = None


def addLogViewerHandler(log_viewer : LogViewerProtocol) -> LogViewerHandler:
    log_viewer_handler = LogViewerHandler(log_viewer)
    log_viewer_handler.setLevel(logging.DEBUG)  # Or whatever level you prefer
    log_viewer_handler.setFormatter(formatter)  # Use the same formatter as other handlers
    logger.addHandler(log_viewer_handler)
    return log_viewer_handler


# TODO review logging levels for console, file, viewer
