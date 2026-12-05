"""Destructive tools ask the user, and nothing else runs while they wait."""

import json
import pytest

from unittest.mock import MagicMock

from PyQt6.QtWidgets import QMessageBox

from ConnectEd.app  import ConnectEdApp
from ConnectEd.core import args

from ConnectEd.ai.driver     import AiDriver
from ConnectEd.core.settings import Settings

from ConnectEd.ai.tools.utils import confirmDestructive, confirmationPending


@pytest.fixture
def user_mode(_connect_ed_app_instance : ConnectEdApp, monkeypatch) -> None:
    """Not developer mode, factory settings."""
    _connect_ed_app_instance.setSettings(Settings())
    monkeypatch.setattr(args, "_known_args", args.parser.parse_known_args([])[0])


def _answer(monkeypatch, button, seen : list | None = None) -> None:
    def question(*_args, **_kwargs):
        if seen is not None:
            seen.append(confirmationPending())
        return button
    monkeypatch.setattr(QMessageBox, "question", question)


def test_yes_allows_and_no_refuses(user_mode, monkeypatch) -> None:
    _answer(monkeypatch, QMessageBox.StandardButton.Yes)
    assert confirmDestructive(None, "Close it?") is True  # type: ignore[arg-type]
    _answer(monkeypatch, QMessageBox.StandardButton.No)
    assert confirmDestructive(None, "Close it?") is False  # type: ignore[arg-type]


def test_pending_only_while_the_question_is_open(user_mode, monkeypatch) -> None:
    seen : list[bool] = []
    _answer(monkeypatch, QMessageBox.StandardButton.No, seen)
    assert confirmationPending() is False
    confirmDestructive(None, "Close it?")  # type: ignore[arg-type]
    assert seen == [True]
    assert confirmationPending() is False


def test_pending_is_cleared_when_the_dialog_fails(user_mode, monkeypatch) -> None:
    def question(*_args, **_kwargs):
        raise RuntimeError("no display")
    monkeypatch.setattr(QMessageBox, "question", question)
    with pytest.raises(RuntimeError):
        confirmDestructive(None, "Close it?")  # type: ignore[arg-type]
    assert confirmationPending() is False


def test_developer_mode_does_not_ask(user_mode, monkeypatch) -> None:
    monkeypatch.setattr(args, "_known_args", args.parser.parse_known_args(["--dev"])[0])
    monkeypatch.setattr(QMessageBox, "question", MagicMock(side_effect=AssertionError))
    assert confirmDestructive(None, "Close it?") is True  # type: ignore[arg-type]


def test_setting_off_does_not_ask(user_mode, monkeypatch) -> None:
    from ConnectEd.app import settings
    settings().set("mcp/confirm_destructive", False)
    monkeypatch.setattr(QMessageBox, "question", MagicMock(side_effect=AssertionError))
    assert confirmDestructive(None, "Close it?") is True  # type: ignore[arg-type]


def test_no_tool_runs_while_the_user_is_asked(user_mode, monkeypatch) -> None:
    driver  = AiDriver.__new__(AiDriver)
    results : list[dict] = []

    def question(*_args, **_kwargs):
        # A second call arriving while the dialog's event loop runs.
        results.append(json.loads(driver.call("ping", {})))
        return QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "question", question)
    confirmDestructive(None, "Close it?")  # type: ignore[arg-type]
    assert results == [{
        "ok"    : False,
        "error" : "Waiting for the user to answer a confirmation",
    }]
