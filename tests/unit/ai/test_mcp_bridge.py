"""Unit tests for the bridge that runs MCP tool calls on the GUI thread."""

import json
import threading
import time
import pytest

from concurrent.futures import Future

from PyQt6.QtWidgets import QApplication

from ConnectEd.core          import excepthook
from ConnectEd.ai.mcp.bridge import GuiBridge


class _Driver:
    """Stands in for AiDriver: records the thread each call runs on."""

    def __init__(self, result : str = '{"ok": true}', error : Exception | None = None):
        self.result  = result
        self.error   = error
        self.threads : list[threading.Thread] = []

    def call(self, name : str, arguments : dict) -> str:
        self.threads.append(threading.current_thread())
        if self.error is not None:
            raise self.error
        return self.result


def _submitFromWorker(bridge : GuiBridge, name : str = "tool") -> Future:
    """Submit from another thread, then run the GUI event loop until done."""
    futures : list[Future] = []
    worker = threading.Thread(target=lambda: futures.append(bridge.submit(name, {})))
    worker.start()
    worker.join()
    deadline = time.monotonic() + 5.0
    while not futures[0].done() and time.monotonic() < deadline:
        QApplication.processEvents()
    assert futures[0].done()
    return futures[0]


def test_call_from_worker_runs_on_gui_thread() -> None:
    driver = _Driver()
    future = _submitFromWorker(GuiBridge(driver))  # type: ignore[arg-type]
    assert json.loads(future.result()) == {"ok" : True}
    assert driver.threads == [threading.main_thread()]


def test_exception_reaches_the_future() -> None:
    driver = _Driver(error=RuntimeError("boom"))
    future = _submitFromWorker(GuiBridge(driver))  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="boom"):
        future.result()


def test_cancelled_call_does_not_run() -> None:
    driver = _Driver()
    bridge = GuiBridge(driver)  # type: ignore[arg-type]
    future = bridge.submit("tool", {})
    assert future.cancel()
    QApplication.processEvents()
    assert driver.threads == []


def test_uncaught_errors_are_added_to_the_result(monkeypatch) -> None:
    monkeypatch.setattr(excepthook, "_errors", [ValueError("in a callback")])
    future = _submitFromWorker(GuiBridge(_Driver()))  # type: ignore[arg-type]
    result = json.loads(future.result())
    assert result["ok"] is True
    assert result["uncaught_errors"][0]["type"] == "ValueError"
    assert result["uncaught_errors"][0]["message"] == "in a callback"
    assert excepthook.takeUncaughtErrors() == []
