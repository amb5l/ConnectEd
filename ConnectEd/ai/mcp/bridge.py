"""Runs tool calls from the MCP server thread on the GUI thread.

Qt objects may only be touched from the GUI thread. ``submit`` may be called
from any thread: it queues the call and returns a future, and the slot, which
runs on the GUI thread, completes that future.
"""

from __future__ import annotations

import json

from typing             import Any, Self
from concurrent.futures import Future

from PyQt6.QtCore import Qt, QObject, pyqtSignal

from ...core.excepthook import takeUncaughtErrors

from ..driver import AiDriver

from ..tools.dev import describeErrors


class GuiBridge(QObject):
    """Create on the GUI thread."""

    requested = pyqtSignal(str, object, object)  # name, arguments, future

    _driver : AiDriver

    def __init__(
        self   : Self,
        driver : AiDriver,
        parent : QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._driver = driver
        self.requested.connect(
            self._onRequested,
            Qt.ConnectionType.QueuedConnection,
        )

    def submit(self : Self, name : str, arguments : dict[str, Any]) -> Future[str]:
        """Queue a tool call. The future yields the tool's JSON result."""
        future : Future[str] = Future()
        self.requested.emit(name, arguments, future)
        return future

    def _onRequested(
        self      : Self,
        name      : str,
        arguments : dict[str, Any],
        future    : Future[str],
    ) -> None:
        if not future.set_running_or_notify_cancel():
            return  # the caller gave up waiting
        # Nothing may escape: the caller would wait until its timeout.
        try:
            result = _withUncaughtErrors(self._driver.call(name, arguments))
        except BaseException as e:
            future.set_exception(e)
        else:
            future.set_result(result)


def _withUncaughtErrors(result : str) -> str:
    """Add the exceptions Qt callbacks raised since the last call, if any.

    An edit can succeed while a callback it triggers fails. Reporting those
    failures with the call lets an agent see what its edit broke.
    """
    if not (errors := takeUncaughtErrors()):
        return result
    try:
        fields = json.loads(result)
    except ValueError:
        return result
    if not isinstance(fields, dict):
        return result
    fields["uncaught_errors"] = describeErrors(errors)
    return json.dumps(fields)
