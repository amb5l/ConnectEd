"""Runs work from the MCP server thread on the GUI thread.

Qt objects may only be touched from the GUI thread. ``run`` and ``submit``
may be called from any thread: they queue the work and return a future, and
the slot, which runs on the GUI thread, completes that future.
"""

from __future__ import annotations

import json

from typing             import Any, Self
from collections.abc    import Callable
from concurrent.futures import Future

from PyQt6.QtCore import Qt, QObject, pyqtSignal

from ...core.excepthook import takeUncaughtErrors

from ..driver import AiDriver

from ..tools.dev import describeErrors, modalDialogTitle

CallObserver = Callable[[str, dict[str, Any], str], None]


class GuiBridge(QObject):
    """Create on the GUI thread."""

    requested = pyqtSignal(object, object)  # callable, future

    _driver  : AiDriver
    _on_call : CallObserver | None

    def __init__(
        self    : Self,
        driver  : AiDriver,
        parent  : QObject      | None = None,
        on_call : CallObserver | None = None,
    ) -> None:
        """``on_call(name, arguments, result)`` runs after every tool call."""
        super().__init__(parent)
        self._driver  = driver
        self._on_call = on_call
        self.requested.connect(
            self._onRequested,
            Qt.ConnectionType.QueuedConnection,
        )

    def driver(self : Self) -> AiDriver:
        return self._driver

    def run(self : Self, work : Callable[[], Any]) -> Future[Any]:
        """Queue ``work`` for the GUI thread. The future yields its result."""
        future : Future[Any] = Future()
        self.requested.emit(work, future)
        return future

    def submit(self : Self, name : str, arguments : dict[str, Any]) -> Future[str]:
        """Queue a tool call. The future yields the tool's JSON result."""
        return self.run(lambda: self._call(name, arguments))

    def _call(self : Self, name : str, arguments : dict[str, Any]) -> str:
        result = _withAppState(self._driver.call(name, arguments))
        if self._on_call is not None:
            self._on_call(name, arguments, result)
        return result

    def _onRequested(
        self   : Self,
        work   : Callable[[], Any],
        future : Future[Any],
    ) -> None:
        if not future.set_running_or_notify_cancel():
            return  # the caller gave up waiting
        # Nothing may escape: the caller would wait until its timeout.
        try:
            result = work()
        except BaseException as e:
            future.set_exception(e)
        else:
            future.set_result(result)


def _withAppState(result : str) -> str:
    """Add what the caller should know about the app after its call.

    ``uncaught_errors``: the exceptions Qt callbacks raised since the last
    call. An edit can succeed while a callback it triggers fails, and
    reporting the failure with the call lets an agent see what its edit broke.

    ``modal_dialog``: the title of a modal dialog that is on screen. The
    user can do nothing else until it closes, and the agent may have caused
    it.
    """
    errors = takeUncaughtErrors()
    dialog = modalDialogTitle()
    if not errors and dialog is None:
        return result
    try:
        fields = json.loads(result)
    except ValueError:
        return result
    if not isinstance(fields, dict):
        return result
    if errors:
        fields["uncaught_errors"] = describeErrors(errors)
    if dialog is not None:
        fields["modal_dialog"] = dialog
    return json.dumps(fields)
