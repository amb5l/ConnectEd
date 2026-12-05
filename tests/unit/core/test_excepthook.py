"""The exception hook records errors from Qt callbacks and reports each once."""

import sys

import pytest

import ConnectEd.core.excepthook as excepthook

from collections.abc import Iterator

from PyQt6.QtCore    import QTimer
from PyQt6.QtWidgets import QApplication


@pytest.fixture
def reports(monkeypatch : pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Install the hook with reporting on; collect reports instead of showing them."""
    shown : list[str] = []
    monkeypatch.setattr(
        excepthook, "_showReport",
        lambda exc_type, value, tb: shown.append(str(value)),
    )
    excepthook._seen.clear()
    excepthook.takeUncaughtErrors()
    previous = sys.excepthook
    excepthook.installExceptHook(report=True)
    yield shown
    excepthook.uninstallExceptHook()
    assert sys.excepthook is previous, "uninstall must restore the previous hook"
    excepthook._seen.clear()
    excepthook.takeUncaughtErrors()


def _raiseInSlot(message : str) -> None:
    """Raise from a timer slot, so the error reaches Qt rather than the caller."""
    def slot() -> None:
        raise ValueError(message)
    QTimer.singleShot(0, slot)
    app = QApplication.instance()
    assert app is not None
    for _ in range(5):
        app.processEvents()


def test_error_in_slot_is_recorded_and_reported(reports : list[str]) -> None:
    _raiseInSlot("first")
    errors = excepthook.takeUncaughtErrors()
    assert [str(e) for e in errors] == ["first"]
    assert reports == ["first"]
    assert excepthook.takeUncaughtErrors() == [], "take clears the record"


def test_repeated_error_is_reported_once(reports : list[str]) -> None:
    for _ in range(3):
        _raiseInSlot("again")
    assert len(excepthook.takeUncaughtErrors()) == 3, "every occurrence is recorded"
    assert reports == ["again"], "but reported once"
    _raiseInSlot("different")
    assert reports == ["again", "different"]


def test_no_report_when_reporting_is_off(reports : list[str]) -> None:
    excepthook.installExceptHook(report=False)
    _raiseInSlot("quiet")
    assert [str(e) for e in excepthook.takeUncaughtErrors()] == ["quiet"]
    assert reports == []
