"""Developer tools: offered only when the app runs with ``--dev``.

They let an agent that is testing a change see what its edits did.
"""

from __future__ import annotations

import base64
import traceback

from typing import Any

from PyQt6.QtCore import Qt, QBuffer, QIODevice, QRectF, QTimer

from ...core.check      import checked
from ...core.excepthook import takeUncaughtErrors

from ..refs  import RefRegistry
from ..types import ToolEntry

from .params  import _VIEW_PARAM
from .utils   import aitool, toolError, toolOk
from .private import _drawingSceneFromViewRef

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...widgets.window import Window


_TOOLS : list[ToolEntry] = []

_MAX_TRACEBACK = 4000  # characters of traceback reported per exception
_QUIT_DELAY_MS = 200   # lets the result of quit reach the client first


def describeErrors(errors : list[BaseException]) -> list[dict[str, str]]:
    """Exceptions in a form a tool result can carry."""
    described : list[dict[str, str]] = []
    for error in errors:
        trace = "".join(traceback.format_exception(error))
        described.append({
            "type"      : type(error).__name__,
            "message"   : str(error),
            "traceback" : trace[-_MAX_TRACEBACK:],
        })
    return described


@aitool(
    description = (
        "Take a screenshot of a diagram view, or of the whole application "
        "window when no view is given. Returns a PNG image."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            "view"      : {
                "type"        : "string",
                "description" : (
                    "Diagram view reference. Omit for the whole window."
                ),
            },
            "fit"       : {
                "type"        : "boolean",
                "description" : (
                    "Zoom the view to show the whole sheet first. Default: false."
                ),
            },
            "item"      : {
                "type"        : "string",
                "description" : (
                    "Item reference. Zoom the view to this item first, "
                    "with some of its surroundings."
                ),
            },
            "max_width" : {
                "type"        : "integer",
                "description" : (
                    "Scale the image down to this width in pixels if it is "
                    "wider. Default: 1280."
                ),
            },
        },
    },
    dev = True,
    ui  = True,  # fit and item zoom the view
)
@checked
def screenshot(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    max_width = arguments.get("max_width", 1280)
    if max_width <= 0:
        return toolError("max_width must be positive")
    if "view" in arguments:
        widget = registry.resolve(arguments["view"], kind="view")
        if widget is None:
            return toolError(f"Unknown or stale view: {arguments['view']!r}")
        scene, err = _drawingSceneFromViewRef(registry, arguments["view"])
        if scene is None:
            return toolError(err or "Invalid view")
        target : QRectF | None = None
        if "item" in arguments:
            item = registry.resolve(arguments["item"], kind="item")
            if item is None or item.scene() is not scene:
                return toolError(
                    f"Unknown or stale item: {arguments['item']!r}"
                )
            rect = item.sceneBoundingRect()
            pad = max(rect.width(), rect.height(), 1.0)
            target = rect.adjusted(-pad, -pad, pad, pad)
        elif arguments.get("fit", False):
            target = QRectF(
                0.0,
                0.0,
                scene.getSheetWidth(),
                scene.getSheetHeight(),
            )
        if target is not None:
            widget.fitInView(target, Qt.AspectRatioMode.KeepAspectRatio)
    elif "item" in arguments or arguments.get("fit", False):
        return toolError("fit and item need a view")
    else:
        widget = window
    pixmap = widget.grab()
    if pixmap.width() > max_width:
        pixmap = pixmap.scaledToWidth(
            max_width,
            Qt.TransformationMode.SmoothTransformation,
        )
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not pixmap.save(buffer, "PNG"):
        return toolError("Could not encode the screenshot")
    data = base64.b64encode(bytes(buffer.data().data())).decode("ascii")
    # The MCP server turns "image" into image content.
    return toolOk(
        width  = pixmap.width(),
        height = pixmap.height(),
        image  = {"mime_type" : "image/png", "data" : data},
    )


@aitool(
    description = (
        "Undo the last edit in a diagram view. Returns the text of the "
        "undone step."
    ),
    parameters  = _VIEW_PARAM,
    write       = True,
)
@checked
def undo(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, err = _drawingSceneFromViewRef(registry, arguments["view"])
    if scene is None:
        return toolError(err or "Invalid view")
    stack = scene.undo_stack
    if not stack.canUndo():
        return toolError("Nothing to undo")
    text = stack.undoText()
    stack.undo()
    return toolOk(undone = text)


@aitool(
    description = (
        "Redo the last undone edit in a diagram view. Returns the text of "
        "the redone step."
    ),
    parameters  = _VIEW_PARAM,
    write       = True,
)
@checked
def redo(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, err = _drawingSceneFromViewRef(registry, arguments["view"])
    if scene is None:
        return toolError(err or "Invalid view")
    stack = scene.undo_stack
    if not stack.canRedo():
        return toolError("Nothing to redo")
    text = stack.redoText()
    stack.redo()
    return toolOk(redone = text)


@aitool(
    description = (
        "Return the exceptions raised in Qt callbacks (event handlers, "
        "painting, slots) since they were last reported, oldest first. "
        "Reporting clears them."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {},
    },
    dev = True,
)
@checked
def get_errors(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    return toolOk(errors = describeErrors(takeUncaughtErrors()))


@aitool(
    description = (
        "Close the application. Unsaved changes are discarded without asking. "
        "The result is returned first; the application closes shortly after, "
        "and later calls fail until it is started again."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {},
    },
    write       = True,
    dev         = True,
    destructive = True,
)
@checked
def quit(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    # Developer mode closes documents without the "save changes?" dialog,
    # which would otherwise leave the application open and waiting.
    QTimer.singleShot(_QUIT_DELAY_MS, window.close)
    return toolOk(closing = True)


def _menuActions(window : Window) -> dict[str, Any]:
    """The application's menu actions by their attribute name."""
    from PyQt6.QtGui import QAction
    holder = getattr(window.menuBar(), "_actions", None)
    if holder is None:
        return {}
    return {
        name : action
        for name, action in sorted(vars(holder).items())
        if isinstance(action, QAction)
    }


@aitool(
    description = (
        "List the application's menu actions: name, menu text, whether it "
        "is enabled, and whether it is checked. Names are for invoke_action."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {},
    },
    dev = True,
)
@checked
def list_actions(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    return toolOk(actions = [
        {
            "name"    : name,
            "text"    : action.text(),
            "enabled" : action.isEnabled(),
            **({"checked" : action.isChecked()} if action.isCheckable() else {}),
        }
        for name, action in _menuActions(window).items()
    ])


@aitool(
    description = (
        "Trigger a menu action by name, as if the user chose it. Returns at "
        "once; the action runs just after. If it opens a dialog, the "
        "result of your next call carries modal_dialog: use get_dialog to "
        "see it and cancel_dialog to dismiss it."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            "name" : {
                "type"        : "string",
                "description" : "Action name from list_actions.",
            },
        },
        "required"   : ["name"],
    },
    write = True,
    dev   = True,
)
@checked
def invoke_action(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    action = _menuActions(window).get(arguments["name"])
    if action is None:
        return toolError(f"No action named {arguments['name']!r}")
    if not action.isEnabled():
        return toolError(f"Action {arguments['name']!r} is disabled")
    # Not triggered here: an action that opens a modal dialog would not
    # return until the dialog closed, and this call would never answer.
    QTimer.singleShot(0, action.trigger)
    return toolOk(triggered = arguments["name"])


def modalDialogTitle() -> str | None:
    """The title of the modal dialog on screen, if there is one."""
    from PyQt6.QtWidgets import QApplication
    dialog = QApplication.activeModalWidget()
    if dialog is None:
        return None
    return dialog.windowTitle() or type(dialog).__name__


@aitool(
    description = (
        "Describe the modal dialog on screen: its title, class, the text "
        "it shows, and its buttons. Tool calls keep working while a dialog "
        "is open, but the user cannot use the application until it closes."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {},
    },
    dev = True,
)
@checked
def get_dialog(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    from PyQt6.QtWidgets import QAbstractButton, QApplication, QLabel
    dialog = QApplication.activeModalWidget()
    if dialog is None:
        return toolOk(open = False)
    return toolOk(
        open    = True,
        title   = dialog.windowTitle(),
        kind    = type(dialog).__name__,
        text    = [
            label.text() for label in dialog.findChildren(QLabel)
            if label.text()
        ],
        buttons = [
            button.text().replace("&", "")
            for button in dialog.findChildren(QAbstractButton)
            if button.text() and button.isVisible()
        ],
    )


@aitool(
    description = (
        "Dismiss the modal dialog on screen by cancelling it, as Escape "
        "does. A dialog's other buttons are choices for the user, so there "
        "is no tool that presses them."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {},
    },
    write = True,
    dev   = True,
)
@checked
def cancel_dialog(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    from PyQt6.QtWidgets import QApplication, QDialog
    dialog = QApplication.activeModalWidget()
    if dialog is None:
        return toolError("No dialog is open")
    title = dialog.windowTitle()
    if isinstance(dialog, QDialog):
        dialog.reject()
    else:
        dialog.close()
    return toolOk(cancelled = title)
