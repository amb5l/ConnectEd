"""AI tools that work on any diagram item: inspect, change, move, delete."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt, QPointF

from ...core.check import checked
from ...core.types import DataKind
from ...core.undo  import undoMacro
from ...core.utils import cleanText

from ..refs  import RefRegistry
from ..types import ToolEntry

from .params  import _VIEW_PARAM
from .utils   import aitool, isFinite, toolError, toolOk
from .private import _connectionPoint, _drawingSceneFromViewRef, _itemKind, \
                     _itemsFromRefs, _jsonValue, _propertyValue

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...widgets.window                  import Window
    from ...widgets.graphics.scenes.diagram import DiagramScene


_TOOLS : list[ToolEntry] = []


_ITEMS_PROP = {
    "type"        : "array",
    "description" : "Item references (from get_items or an add tool).",
    "items"       : {"type" : "string"},
}

_VIEW_ITEMS_PARAM = {
    "type"       : "object",
    "properties" : {
        **_VIEW_PARAM["properties"],
        "items" : _ITEMS_PROP,
    },
    "required"   : ["view", "items"],
}


def _sceneAndItems(
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> tuple[DiagramScene | None, list[Any], str | None]:
    scene, err = _drawingSceneFromViewRef(registry, arguments["view"])
    if scene is None:
        return None, [], err or "Invalid view"
    items, err = _itemsFromRefs(registry, scene, arguments.get("items", []))
    if err is not None:
        return None, [], err
    return scene, items, None


def _writable(prop : Any) -> bool:
    return bool(prop.isCustom() or prop.writeable())


def _wireEnds(segment : Any) -> dict[str, float]:
    line = segment.sceneLine()
    return {
        "x1" : line.x1(),
        "y1" : line.y1(),
        "x2" : line.x2(),
        "y2" : line.y2(),
    }


def _details(registry : RefRegistry, item : Any) -> dict[str, Any]:
    from ...widgets.graphics.properties     import PropertiesMixin
    from ...widgets.graphics.items.port_pin import PortPinMixin
    from ...widgets.graphics.items.segment  import SegmentItem
    from ...widgets.graphics.items.tap      import TapItem
    row : dict[str, Any] = {
        "ref"  : registry.issue("item", item),
        "kind" : _itemKind(item),
    }
    parent = item.parentItem()
    if parent is not None:
        row["parent"] = registry.issue("item", parent)
    rect = item.sceneBoundingRect()
    row["bounds"] = {
        "left"   : rect.left(),
        "top"    : rect.top(),
        "width"  : rect.width(),
        "height" : rect.height(),
    }
    if isinstance(item, SegmentItem):
        row.update(_wireEnds(item))
    if isinstance(item, PropertiesMixin):
        row["properties"] = {
            name : _jsonValue(prop.value())
            for name, prop in item.properties.items()
        }
        read_only = [
            name for name, prop in item.properties.items()
            if not _writable(prop)
        ]
        if read_only:
            row["read_only"] = read_only
    if (point := _connectionPoint(item)) is not None:
        row["connection_point"] = point
    if isinstance(item, TapItem):
        minor = item.minorNode().scenePos()
        row["minor_connection_point"] = {"x" : minor.x(), "y" : minor.y()}
    pins : list[dict[str, Any]] = []
    for child in item.childItems():
        if not isinstance(child, PortPinMixin):
            continue
        pin : dict[str, Any] = {
            "ref"  : registry.issue("item", child),
            "kind" : _itemKind(child),
            "name" : child.properties["Name"].value()
                     if "Name" in child.properties else "",
        }
        if (point := _connectionPoint(child)) is not None:
            pin["connection_point"] = point
        pins.append(pin)
    if pins:
        row["pins"] = pins
    return row


@aitool(
    description = (
        "Describe items in full: kind, bounds, every property with its "
        "value, the point where a wire attaches, and the pins of a block or "
        "gate with their refs and attachment points. Use it to learn which "
        "properties set_properties can change."
    ),
    parameters  = _VIEW_ITEMS_PARAM,
)
@checked
def get_item_details(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, items, err = _sceneAndItems(registry, arguments)
    if scene is None:
        return toolError(err or "Invalid view")
    return toolOk(items = [_details(registry, item) for item in items])


@aitool(
    description = (
        "Return the wires (connection segments) in a view, each with its "
        "ref and end points. Wires are not listed by get_items."
    ),
    parameters  = _VIEW_PARAM,
)
@checked
def get_wires(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, err = _drawingSceneFromViewRef(registry, arguments["view"])
    if scene is None:
        return toolError(err or "Invalid view")
    from ...widgets.graphics.items.segment import SegmentItem
    wires = [
        {"ref" : registry.issue("item", item), **_wireEnds(item)}
        for item in scene.items()
        if isinstance(item, SegmentItem) and not item.isLink()
    ]
    wires.sort(key=lambda wire : (wire["y1"], wire["x1"], wire["y2"], wire["x2"]))
    return toolOk(wires = wires)


@aitool(
    description = (
        "Set properties of items, or of the diagram itself when items is "
        "omitted (Name, Sheet Name, Sheet Width, Sheet Height, Margin, "
        "Border). Every item gets every property given, so they must all "
        "have it. Values use the forms get_item_details reports: numbers, "
        "booleans, and text such as \"in\", \"Top Left\" or \"#FF0000\". "
        "A name no item has yet adds a custom text property. One undo step."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_PARAM["properties"],
            "items"      : _ITEMS_PROP,
            "properties" : {
                "type"        : "object",
                "description" : "Property names and their new values.",
            },
        },
        "required"   : ["view", "properties"],
    },
    write = True,
)
@checked
def set_properties(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, items, err = _sceneAndItems(registry, arguments)
    if scene is None:
        return toolError(err or "Invalid view")
    from ...widgets.graphics.properties import PropertiesMixin, propertyNameError
    from ...widgets.graphics.items.gate import LogicGateItem
    owners : list[Any] = items or [scene]
    changes = arguments["properties"]
    if not changes:
        return toolError("properties is empty")
    # Check everything first, so a bad value changes nothing.
    edits : list[tuple[Any, str, Any, Any]] = []  # owner, name, property, value
    to_block = changes.get("Block")
    for owner in owners:
        if not isinstance(owner, PropertiesMixin):
            return toolError(f"{_itemKind(owner)} items have no properties")
        for name, value_in in changes.items():
            prop = owner.properties.get(name)
            if isinstance(value_in, str):
                multiline = prop is not None and prop.multiline()
                if name == "Text" and to_block is not None:
                    multiline = to_block in (True, "True")
                value_in = cleanText(value_in, multiline)
            if prop is None:
                if not isinstance(value_in, str):
                    return toolError(
                        f"{_itemKind(owner)} has no property {name!r}; a new "
                        "custom property needs a text value"
                    )
                if (err := propertyNameError(name)) is not None:
                    return toolError(err)
                edits.append((owner, name, None, value_in))
                continue
            if not _writable(prop):
                return toolError(f"Property {name!r} is read-only")
            value, err = _propertyValue(prop.kind(), value_in)
            if err is not None:
                return toolError(f"{name}: {err}")
            if name == "Inputs" and isinstance(owner, LogicGateItem):
                if (err := owner.inputsError(value)) is not None:
                    return toolError(err)
            edits.append((owner, name, prop, value))
    with undoMacro(scene.undo_stack, "AI: set properties"):
        for owner, name, prop, value in edits:
            if prop is None:
                scene.addProperty(owner, name, DataKind.STR, value, undoable=True)
            else:
                scene.editProperty(owner, prop, value=value, undoable=True)
    return toolOk(changed = len(edits))


@aitool(
    description = (
        "Delete custom properties from an item (those added with "
        "set_properties). Built-in properties cannot be deleted."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_PARAM["properties"],
            "item"  : {"type" : "string", "description" : "Item reference."},
            "names" : {
                "type"        : "array",
                "description" : "Names of the custom properties to delete.",
                "items"       : {"type" : "string"},
            },
        },
        "required"   : ["view", "item", "names"],
    },
    write = True,
)
@checked
def delete_properties(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, err = _drawingSceneFromViewRef(registry, arguments["view"])
    if scene is None:
        return toolError(err or "Invalid view")
    items, err = _itemsFromRefs(registry, scene, [arguments["item"]])
    if err is not None:
        return toolError(err)
    owner = items[0]
    props : list[Any] = []
    for name in arguments["names"]:
        prop = getattr(owner, "properties", {}).get(name)
        if prop is None:
            return toolError(f"No property {name!r}")
        if not prop.isCustom():
            return toolError(f"Property {name!r} is built in")
        props.append(prop)
    with undoMacro(scene.undo_stack, "AI: delete properties"):
        for prop in props:
            scene.delProperty(owner, prop, undoable=True)
    return toolOk(deleted = len(props))


@aitool(
    description = (
        "Move items by an offset in scene coordinates. Wires attached to a "
        "moved item follow it. A pin that lands on a wire or another pin "
        "connects to it, and one that leaves another pin is disconnected. "
        "One undo step."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_ITEMS_PARAM["properties"],
            "dx" : {"type" : "number", "description" : "Offset along X."},
            "dy" : {"type" : "number", "description" : "Offset along Y."},
        },
        "required"   : ["view", "items", "dx", "dy"],
    },
    write = True,
)
@checked
def move_items(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, items, err = _sceneAndItems(registry, arguments)
    if scene is None:
        return toolError(err or "Invalid view")
    offset = QPointF(arguments["dx"], arguments["dy"])
    if offset.isNull():
        return toolError("dx and dy are both zero")
    before = scene.undo_stack.index()
    with undoMacro(scene.undo_stack, "AI: move"):
        scene.editMove(items, offset, undoable=True)
    if scene.undo_stack.index() == before:
        return toolError("None of the items can be moved")
    return toolOk(moved = len(items))


@aitool(
    description = (
        "Rotate items by 90 degrees. Each item turns about its own origin, "
        "or all turn together about a point when about is given. Wires turn "
        "only with about: they are redrawn where the turn takes them, so "
        "include the wires between the items you turn. Wires left out stay "
        "where they are and are detached from the turned items. A pin that "
        "lands on a wire or another pin connects to it, and one that leaves "
        "another pin is disconnected. One undo step."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_ITEMS_PARAM["properties"],
            "direction" : {
                "type"        : "string",
                "description" : "cw (clockwise) or ccw (counterclockwise).",
                "enum"        : ["cw", "ccw"],
            },
            "about"     : {
                "type"        : "object",
                "description" : "Optional centre of rotation in scene coordinates.",
                "properties"  : {
                    "x" : {"type" : "number"},
                    "y" : {"type" : "number"},
                },
                "required"    : ["x", "y"],
            },
        },
        "required"   : ["view", "items", "direction"],
    },
    write = True,
)
@checked
def rotate_items(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, items, err = _sceneAndItems(registry, arguments)
    if scene is None:
        return toolError(err or "Invalid view")
    about, err = _point(arguments.get("about"), "about", optional=True)
    if err is not None:
        return toolError(err)
    from ...widgets.graphics.items.segment import SegmentItem
    if about is None and any(isinstance(item, SegmentItem) for item in items):
        return toolError("A wire can only be rotated about a point: give about")
    with undoMacro(scene.undo_stack, "AI: rotate"):
        if arguments["direction"] == "cw":
            scene.editRotateCW(items, about, undoable=True)
        else:
            scene.editRotateCCW(items, about, undoable=True)
    return toolOk(rotated = len(items))


@aitool(
    description = (
        "Delete items: any item, a block pin, or a wire (refs from "
        "get_wires). The netlist follows. One undo step."
    ),
    parameters  = _VIEW_ITEMS_PARAM,
    write       = True,
)
@checked
def delete_items(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, items, err = _sceneAndItems(registry, arguments)
    if scene is None:
        return toolError(err or "Invalid view")
    before = scene.undo_stack.index()
    with undoMacro(scene.undo_stack, "AI: delete"):
        scene.editDelete(items, undoable=True)
    if scene.undo_stack.index() == before:
        return toolError("None of the items can be deleted")
    return toolOk(deleted = len(items))


@aitool(
    description = (
        "Copy items and place the copies offset from the originals. Returns "
        "the refs of the copies. Copied wires are returned by get_wires. "
        "One undo step."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_ITEMS_PARAM["properties"],
            "dx" : {"type" : "number", "description" : "Offset along X."},
            "dy" : {"type" : "number", "description" : "Offset along Y."},
        },
        "required"   : ["view", "items", "dx", "dy"],
    },
    write = True,
)
@checked
def duplicate_items(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, items, err = _sceneAndItems(registry, arguments)
    if scene is None:
        return toolError(err or "Invalid view")
    from ...widgets.graphics.items.mixin.clone import ItemCloneMixin
    from ...widgets.graphics.items.segment     import SegmentItem, \
                                                      SegmentPastePreviewItem
    clones : list[Any] = []
    for item in items:
        if item.parentItem() is not None:
            return toolError("Only top-level items can be duplicated")
        if isinstance(item, SegmentItem):
            clones.append(SegmentPastePreviewItem.fromSegment(item))
        elif isinstance(item, ItemCloneMixin):
            clones.append(item.clone())
        else:
            return toolError(f"{_itemKind(item)} items cannot be duplicated")
    # They stack like the originals, in whatever order those were given.
    copy_of = dict(zip(items, clones, strict=True))
    for item in scene.inOrder(items):
        scene.addItem(copy_of[item])
    return _placeCopies(
        registry, scene, clones, QPointF(arguments["dx"], arguments["dy"])
    )


def _placeCopies(
    registry : RefRegistry,
    scene    : DiagramScene,
    copies   : list[Any],
    offset   : QPointF,
) -> str:
    """Add cloned or pasted items to the scene, moved by ``offset``."""
    from ...widgets.graphics.items.segment import SegmentPastePreviewItem
    if not copies:
        return toolError("Nothing to place")
    # As the paste interaction does: the copies join the scene as previews,
    # move to their place, and addPasted then makes them real in one step.
    for copy in copies:
        if copy.scene() is not scene:
            scene.addItem(copy)
        copy.moveBy(offset.x(), offset.y())
    scene.addPasted(copies, undoable=True)
    return toolOk(items = [
        registry.issue("item", copy)
        for copy in copies
        if not isinstance(copy, SegmentPastePreviewItem)
    ])


@aitool(
    description = (
        "Copy items to the clipboard, as Edit > Copy does. The system "
        "clipboard is replaced."
    ),
    parameters  = _VIEW_ITEMS_PARAM,
    write       = True,
)
@checked
def copy_items(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, items, err = _sceneAndItems(registry, arguments)
    if scene is None:
        return toolError(err or "Invalid view")
    if not items:
        return toolError("items is empty")
    scene.copy(items, QPointF(0.0, 0.0))
    return toolOk(copied = len(items))


@aitool(
    description = (
        "Cut items to the clipboard, as Edit > Cut does: copy, then delete. "
        "The system clipboard is replaced. One undo step."
    ),
    parameters  = _VIEW_ITEMS_PARAM,
    write       = True,
)
@checked
def cut_items(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, items, err = _sceneAndItems(registry, arguments)
    if scene is None:
        return toolError(err or "Invalid view")
    if not items:
        return toolError("items is empty")
    scene.copy(items, QPointF(0.0, 0.0))
    with undoMacro(scene.undo_stack, "AI: cut"):
        scene.editDelete(items, undoable=True)
    return toolOk(cut = len(items))


@aitool(
    description = (
        "Paste the diagram items on the clipboard into a view, moved by an "
        "offset from where they were copied. Returns the refs of the new "
        "items. One undo step."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_PARAM["properties"],
            "dx" : {"type" : "number", "description" : "Offset along X."},
            "dy" : {"type" : "number", "description" : "Offset along Y."},
        },
        "required"   : ["view", "dx", "dy"],
    },
    write = True,
)
@checked
def paste_items(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, err = _drawingSceneFromViewRef(registry, arguments["view"])
    if scene is None:
        return toolError(err or "Invalid view")
    copies, _origin = scene.paste()
    if not copies:
        return toolError("The clipboard holds no diagram items")
    return _placeCopies(
        registry, scene, copies, QPointF(arguments["dx"], arguments["dy"])
    )


@aitool(
    description = (
        "Select items in a view, replacing the selection, so the user can "
        "see them. An empty list clears the selection. Optionally zoom the "
        "view to them."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_ITEMS_PARAM["properties"],
            "zoom" : {
                "type"        : "boolean",
                "description" : "Zoom the view to the items. Default: false.",
            },
        },
        "required"   : ["view"],
    },
    ui = True,
)
@checked
def select_items(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, items, err = _sceneAndItems(registry, arguments)
    if scene is None:
        return toolError(err or "Invalid view")
    scene.clearSelection()
    for item in items:
        item.setSelected(True)
    if items and arguments.get("zoom", False):
        rect = items[0].sceneBoundingRect()
        for item in items[1:]:
            rect = rect.united(item.sceneBoundingRect())
        pad = max(rect.width(), rect.height(), 1.0) / 2
        if (view := registry.resolve(arguments["view"], kind="view")) is not None:
            view.fitInView(
                rect.adjusted(-pad, -pad, pad, pad),
                Qt.AspectRatioMode.KeepAspectRatio,
            )
    return toolOk(selected = len(items))


@aitool(
    description = "Return the refs and kinds of the selected items in a view.",
    parameters  = _VIEW_PARAM,
)
@checked
def get_selection(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, err = _drawingSceneFromViewRef(registry, arguments["view"])
    if scene is None:
        return toolError(err or "Invalid view")
    # Selecting an item selects its parts too: report only the item.
    selected = scene._selectedItems()
    return toolOk(items = [
        {"ref" : registry.issue("item", item), "kind" : _itemKind(item)}
        for item in selected
        if item.parentItem() not in selected
    ])


def _point(
    value    : Any,
    name     : str,
    optional : bool = False,
) -> tuple[QPointF | None, str | None]:
    """A scene point from ``{"x": ..., "y": ...}``."""
    if value is None and optional:
        return None, None
    if not isinstance(value, dict):
        return None, f"{name} must be an object with x and y"
    x, y = value.get("x"), value.get("y")
    for coord in (x, y):
        if not isinstance(coord, (int, float)) or isinstance(coord, bool):
            return None, f"{name} needs numeric x and y"
        if not isFinite(coord):
            return None, f"{name} needs finite x and y"
    return QPointF(float(x), float(y)), None
