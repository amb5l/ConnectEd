"""Unit tests for the developer-mode AI tools."""

import json
import time

from unittest.mock import MagicMock

from PyQt6.QtWidgets import QApplication

from ConnectEd.ai.refs  import RefRegistry
from ConnectEd.ai.tools import dev

from ConnectEd.ai.tools.dev import quit as quit_tool


def test_quit_answers_first_and_closes_after(monkeypatch) -> None:
    monkeypatch.setattr(dev, "_QUIT_DELAY_MS", 10)
    window = MagicMock()
    result = json.loads(quit_tool(window, RefRegistry(), {}))
    assert result == {"ok" : True, "closing" : True}
    window.close.assert_not_called()
    deadline = time.monotonic() + 5.0
    while not window.close.called and time.monotonic() < deadline:
        QApplication.processEvents()
    window.close.assert_called_once()
