from __future__ import annotations

import json
import math
import sys

from typing          import Any, cast
from types           import ModuleType
from collections.abc import Callable
from functools       import wraps

from ...core.check import checked
from ...core.utils import cleanText

from ..types import ToolSpec, ToolEntry
from ..refs  import RefRegistry

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...widgets.window import Window


def _toolsForModule(module : ModuleType) -> list[ToolEntry]:
    tools = getattr(module, "_TOOLS", None)
    if tools is None:
        tools = []
        cast(Any, module)._TOOLS = tools
    return cast(list[ToolEntry], tools)


MAX_ARRAY_ITEMS  = 1000     # items one array argument may hold
MAX_STRING_CHARS = 100_000  # characters one string argument may hold

_TYPE_NAMES = {
    "string"  : "a string",
    "number"  : "a number",
    "integer" : "an integer",
    "boolean" : "true or false",
    "array"   : "an array",
    "object"  : "an object",
}


def isFinite(value : int | float) -> bool:
    """False for infinity, NaN, and integers too large for a float. JSON can
    carry all three (``1e999`` parses as infinity)."""
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _cleanArg(value : Any) -> Any:
    """``value`` with the text in it made fit to save, as single lines."""
    if isinstance(value, str):
        return cleanText(value)
    if isinstance(value, list):
        return [_cleanArg(entry) for entry in value]
    if isinstance(value, dict):
        return {key : _cleanArg(entry) for key, entry in value.items()}
    return value


def _checkArg(key : str, typ : str, value : Any) -> tuple[Any, str | None]:
    """``value`` as the tool will see it, or why it is not a ``typ``."""
    ok : bool
    match typ:
        case "string":
            ok = isinstance(value, str)
        case "number":
            ok = isinstance(value, (int, float)) and not isinstance(value, bool)
        case "integer":
            ok = isinstance(value, int) and not isinstance(value, bool)
        case "boolean":
            ok = isinstance(value, bool)
        case "array":
            ok = isinstance(value, list)
        case "object":
            ok = isinstance(value, dict)
        case _:
            raise TypeError(f"parseToolArgs: unsupported type {typ!r} for {key!r}")
    if not ok:
        return None, f"{key} must be {_TYPE_NAMES[typ]}"
    # Limits keep a runaway caller from freezing the GUI thread.
    if typ == "string" and len(value) > MAX_STRING_CHARS:
        return None, f"{key} is longer than {MAX_STRING_CHARS} characters"
    if typ == "array" and len(value) > MAX_ARRAY_ITEMS:
        return None, f"{key} has more than {MAX_ARRAY_ITEMS} items"
    if typ == "number":
        if not isFinite(value):
            return None, f"{key} must be a finite number"
        return float(value), None
    return value, None


def parseToolArgs(
    arguments  : dict[str, Any],
    parameters : dict[str, Any],
) -> tuple[dict[str, Any] | None, str | None]:
    """Check ``arguments`` against a tool's JSON-Schema parameter object.

    Returns the arguments the tool may rely on, or an error result. A wrong
    type, an unknown name and a missing required argument are all errors: the
    caller is a model, and a clear message lets it correct the call. An
    optional argument that is null or an empty string counts as not given.
    """
    if not isinstance(arguments, dict):
        return None, toolError("Arguments must be an object")
    required   = parameters.get("required") or []
    properties = parameters.get("properties") or {}
    values     : dict[str, Any] = {}
    for key in arguments:
        if key not in properties:
            known = ", ".join(properties) or "none"
            return None, toolError(f"Unknown argument {key!r}. Arguments: {known}")
    for key, prop in properties.items():
        value = arguments.get(key)
        typ   = prop.get("type", "string")
        # The tools clean the property values in an object: they know which
        # of them may have several lines.
        if typ != "object":
            value = _cleanArg(value)
        empty = value is None or value == "" or (typ == "array" and value == [])
        if key in required and empty:
            return None, toolError(f"{key} is required")
        if value is None or value == "":
            continue
        value, err = _checkArg(key, typ, value)
        if err is not None:
            return None, toolError(err)
        if "enum" in prop and value not in prop["enum"]:
            choices = ", ".join(str(choice) for choice in prop["enum"])
            return None, toolError(f"{key} must be one of: {choices}")
        values[key] = value
    return values, None


def aitool(
    description : str,
    parameters  : dict,
    *,
    write       : bool = False,
    dev         : bool = False,
    destructive : bool = False,
    ui          : bool = False,
) -> Callable:
    """Register a tool. ``write`` says it edits a document; ``ui`` says it
    changes only what the user sees (the selection, the zoom, the active
    window). A tool with neither is read-only."""
    def decorate(fn : Callable) -> Callable:
        spec = ToolSpec(
            name        = fn.__name__,
            description = description,
            parameters  = parameters,
        )

        @wraps(fn)
        def wrapper(
            window    : Window,
            registry  : RefRegistry,
            arguments : dict[str, Any],
        ) -> str:
            args, err = parseToolArgs(arguments, parameters)
            if err is not None:
                return err
            # An edit must not land in the preview of something the user is
            # part way through.
            if write and "view" in args:
                view = registry.resolve(args["view"], kind="view")
                if view is not None and (scene := view.scene()) is not None:
                    scene.endInteractions()
            return fn(window, registry, args)

        module = sys.modules.get(fn.__module__)
        if module is None:
            raise RuntimeError(f"Cannot resolve module for {fn.__name__!r}")
        _toolsForModule(module).append(ToolEntry(
            spec,
            wrapper,
            write       = write,
            dev         = dev,
            destructive = destructive,
            ui          = ui,
        ))
        return wrapper
    return decorate


def toolError(message : str) -> str:
    return json.dumps({
        "ok"    : False,
        "error" : message,
    })


def toolOk(**fields : Any) -> str:
    return json.dumps({
        "ok" : True,
        **fields,
    })


@checked
def callTool(
    name      : str,
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    from . import availableTools
    for entry in availableTools():
        if entry.spec.name == name:
            return entry.fn(window, registry, arguments)
    return toolError(f"Unknown tool: {name!r}")


_confirming = 0  # confirmation dialogs waiting for the user's answer


def confirmationPending() -> bool:
    """True while the user is being asked to allow a destructive action.

    The dialog runs its own event loop, so further tool calls could arrive
    while it is open. They are refused (see ``AiDriver.call``): the answer
    must be the user's, and nothing an agent does may alter or dismiss the
    question.
    """
    return _confirming > 0


def confirmDestructive(window : Window, text : str) -> bool:
    """Ask the user before a tool does something that cannot be undone.

    Returns True to go ahead. Nothing is asked in developer mode (``--dev``),
    where the caller is an agent testing the app, or when the user has
    turned ``mcp/confirm_destructive`` off.
    """
    global _confirming
    from PyQt6.QtWidgets import QMessageBox

    from ...app       import settings
    from ...core.args import knownArgs
    if knownArgs().dev or not settings().get("mcp/confirm_destructive"):
        return True
    _confirming += 1
    try:
        button = QMessageBox.question(
            window,
            "Confirm AI action",
            f"{text}\n\nAllow this?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
    finally:
        _confirming -= 1
    return button == QMessageBox.StandardButton.Yes
