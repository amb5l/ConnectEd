"""The log file is capped and kept out of the working directory (review §2)."""

from __future__ import annotations

import logging
import pytest

from collections.abc import Iterator
from pathlib         import Path

from ConnectEd.core      import log

from ConnectEd.core.defs import LOG_FILENAME, SETTINGS_DIR_ENV


@pytest.fixture
def data_dir(tmp_path : Path, monkeypatch : pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv(SETTINGS_DIR_ENV, str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    yield tmp_path / "data"
    log.stopFileLog()


def _text(path : Path) -> str:
    return path.read_text(encoding="utf-8")


def test_importing_the_app_writes_no_log_file() -> None:
    assert log._file_handler is None
    assert not any(
        isinstance(handler, logging.FileHandler) for handler in log.logger.handlers
    )


def test_the_log_goes_to_the_data_directory(data_dir : Path, tmp_path : Path) -> None:
    path = log.startFileLog()
    assert path == data_dir / LOG_FILENAME, "the directory is made if missing"
    log.logger.info("hello from the test")
    log.stopFileLog()
    assert "hello from the test" in _text(data_dir / LOG_FILENAME)
    assert not (tmp_path / LOG_FILENAME).exists(), "nothing in the working directory"


def test_debug_records_are_kept_only_when_asked_for(data_dir : Path) -> None:
    log.startFileLog()
    log.logger.debug("quiet detail")
    log.logger.info("normal record")
    log.startFileLog(debug=True)   # replaces the first handler
    log.logger.debug("loud detail")
    log.stopFileLog()
    text = _text(data_dir / LOG_FILENAME)
    assert "normal record" in text and "loud detail" in text
    assert "quiet detail" not in text
    assert text.count("normal record") == 1, "one handler at a time"


def test_the_log_is_capped(data_dir : Path, monkeypatch : pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(log, "LOG_MAX_BYTES", 2000)
    monkeypatch.setattr(log, "LOG_BACKUPS", 2)
    log.startFileLog()
    for index in range(400):
        log.logger.info(f"record {index:04d}")
    log.stopFileLog()
    files = sorted(file.name for file in data_dir.iterdir())
    assert files == [LOG_FILENAME, f"{LOG_FILENAME}.1", f"{LOG_FILENAME}.2"]
    assert all(file.stat().st_size <= 2000 for file in data_dir.iterdir())
    assert "record 0399" in _text(data_dir / LOG_FILENAME), "the newest are kept"


def test_a_log_that_cannot_be_rotated_is_still_written(
    data_dir    : Path,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    """Another running copy of the app has it open, on Windows."""
    def refuse(self : object, source : str, dest : str) -> None:
        raise PermissionError("in use")

    monkeypatch.setattr(log, "LOG_MAX_BYTES", 2000)
    monkeypatch.setattr(log.LogFileHandler, "rotate", refuse)
    monkeypatch.setattr(logging, "raiseExceptions", True)
    log.startFileLog()
    for index in range(100):
        log.logger.info(f"record {index:04d}")
    log.stopFileLog()
    text = _text(data_dir / LOG_FILENAME)
    missing = [index for index in range(100) if f"record {index:04d}" not in text]
    assert missing == [], "no record is lost"


def test_no_log_file_is_not_fatal(tmp_path : Path, monkeypatch : pytest.MonkeyPatch) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setenv(SETTINGS_DIR_ENV, str(blocker / "data"))
    assert log.startFileLog() is None
    log.logger.info("still fine")
