"""Exceptions that reach Qt's event loop.

PyQt aborts the process when an exception escapes a slot or a virtual method
(an event handler, ``itemChange``, ``paint``...) unless ``sys.excepthook`` is
replaced. ``installExceptHook`` replaces it, so such an error is logged,
reported to the user once, and the application keeps running with its
documents open. Any diagram interaction in progress is cancelled, because the
error may have left it half-applied.

In developer mode (``--dev``) nothing is shown. The errors are recorded, and
``main()`` fails a script that leaves any behind, so a test cannot pass while
a callback is failing.
"""

from __future__ import annotations

import sys
import threading
import traceback

from types           import TracebackType
from collections.abc import Callable

from .log import logger

ExceptHook = Callable[
    [type[BaseException], BaseException, TracebackType | None], object
]

_errors   : list[BaseException] = []
_seen     : dict[tuple[str, str, str], int] = {}  # signature -> occurrences
_report   : bool = True
_previous : ExceptHook | None = None
_box      : object     | None = None  # the message box on screen, if any


def installExceptHook(report : bool) -> None:
    """Handle uncaught exceptions. ``report`` shows each new one to the user."""
    global _report, _previous
    _report = report
    if _previous is None:
        _previous = sys.excepthook
    sys.excepthook = _hook


def uninstallExceptHook() -> None:
    global _previous
    if _previous is not None:
        sys.excepthook = _previous
        _previous = None


def takeUncaughtErrors() -> list[BaseException]:
    """The exceptions handled since the last call, oldest first."""
    errors = list(_errors)
    _errors.clear()
    return errors


def _signature(
    exc_type : type[BaseException],
    value    : BaseException,
    tb       : TracebackType | None,
) -> tuple[str, str, str]:
    frames = traceback.extract_tb(tb)
    where = f"{frames[-1].filename}:{frames[-1].lineno}" if frames else ""
    return exc_type.__name__, str(value), where


def _hook(
    exc_type : type[BaseException],
    value    : BaseException,
    tb       : TracebackType | None,
) -> None:
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, value, tb)
        return
    _errors.append(value)
    # Log a repeated error once: one raised by paint() recurs on every repaint.
    signature = _signature(exc_type, value, tb)
    _seen[signature] = _seen.get(signature, 0) + 1
    if _seen[signature] > 1:
        return
    logger.error("Unhandled exception", exc_info=(exc_type, value, tb))
    if threading.current_thread() is not threading.main_thread():
        return  # widgets belong to the main thread
    # An error escaping the hook would abort the process after all.
    try:
        _cancelInteractions()
        if _report:
            _showReport(exc_type, value, tb)
    except Exception:
        logger.exception("Error while handling an unhandled exception")


def _cancelInteractions() -> None:
    """Return every diagram view with a live interaction to idle."""
    from ..app import app
    if (window := app().window()) is None:
        return  # CLI mode: no views
    # Only once the window exists: views.diagram and widgets.window import
    # each other, and the window module must be imported first.
    from ..widgets.graphics.views.diagram import DiagramView
    for subwindow in window.mdiArea().subWindowList():
        view = subwindow.widget()
        if not isinstance(view, DiagramView) or view.interaction is None:
            continue
        try:
            view.state.go(view.stateIdle)
        except Exception:
            logger.exception("Could not cancel the interaction after an error")
            view.interaction = None
            view.state = view.stateIdle


def _showReport(
    exc_type : type[BaseException],
    value    : BaseException,
    tb       : TracebackType | None,
) -> None:
    """Show the error without blocking: a modal box would run a nested event
    loop inside the hook. While one box is open, later errors are only logged."""
    global _box
    from PyQt6.QtCore    import Qt
    from PyQt6.QtWidgets import QMessageBox
    from ..app import app
    if isinstance(_box, QMessageBox) and _box.isVisible():
        return
    box = QMessageBox(
        QMessageBox.Icon.Critical,
        "Unexpected error",
        "ConnectEd hit an unexpected error and cancelled the current "
        "operation. Your documents are still open, but saving them soon is "
        "advisable.\n\n"
        f"{exc_type.__name__}: {value}\n\n"
        "Details are in the log.",
        QMessageBox.StandardButton.Ok,
        app().window(),
    )
    box.setDetailedText("".join(traceback.format_exception(exc_type, value, tb)))
    box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    box.show()
    _box = box
