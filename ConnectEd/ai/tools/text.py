from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QPointF

from ...core.check import checked
from ...core.types import RectHandleId

from ..refs  import RefRegistry
from ..types import ToolEntry

from .utils   import aitool, toolError, toolOk
from .private import _drawingSceneFromViewRef

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...widgets.window import Window


_TOOLS : list[ToolEntry] = []


_ORIGINS = {origin.value : origin for origin in RectHandleId}

_TEXT_PARAM_PROPS = {
    "view"   : {
        "type"        : "string",
        "description" : "Diagram view reference from get_active_view.",
    },
    "text"   : {
        "type"        : "string",
        "description" : "The text to show.",
    },
    "x"      : {
        "type"        : "number",
        "description" : "X of the text's origin in scene coordinates.",
    },
    "y"      : {
        "type"        : "number",
        "description" : "Y of the text's origin in scene coordinates.",
    },
    "origin" : {
        "type"        : "string",
        "description" : (
            "Which point of the text's rectangle sits at (x, y). "
            "Default: Top Left. Use Middle Center to centre the text on (x, y)."
        ),
        "enum"        : list(_ORIGINS),
    },
}

@aitool(
    description = (
        "Add a line of decorative text to the diagram at a position. "
        "Returns the text item's reference."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : _TEXT_PARAM_PROPS,
        "required"   : ["view", "text", "x", "y"],
    },
    write = True,
)
@checked
def add_text(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    origin_name = arguments.get("origin", RectHandleId.TOP_LEFT.value)
    if (origin := _ORIGINS.get(origin_name)) is None:
        return toolError(
            f"origin must be one of: {', '.join(_ORIGINS)}"
        )
    scene, err = _drawingSceneFromViewRef(registry, arguments["view"])
    if scene is None:
        return toolError(err or "Invalid view")
    from ...widgets.graphics.items.text import TextItem
    item = TextItem(
        text   = arguments["text"],
        pos    = QPointF(arguments["x"], arguments["y"]),
        origin = origin,
    )
    scene.addItems([item], undoable=True)
    return toolOk(ref = registry.issue("item", item))
