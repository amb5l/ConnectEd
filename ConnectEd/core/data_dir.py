"""Where the app keeps its own files: the log, the MCP token."""

from __future__ import annotations

import os

from pathlib import Path

from PyQt6.QtCore import QStandardPaths

from .defs import APP_NAME, SETTINGS_DIR_ENV


def dataDir() -> Path:
    """The per-user data directory, or the settings directory when the
    settings are redirected there (as tests do). It may not exist yet."""
    if settings_dir := os.environ.get(SETTINGS_DIR_ENV):
        return Path(settings_dir)
    base = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.GenericDataLocation
    )
    return Path(base) / APP_NAME
