"""AI tools that place new items, as the Place menu does."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QPointF

from ...core.check import checked
from ...core.types import Direction
from ...core.undo  import undoMacro
from ...core.utils import cleanText

from ..refs  import RefRegistry
from ..types import ToolEntry

from .params  import _VIEW_PARAM
from .utils   import aitool, toolError, toolOk
from .items   import _details, _point
from .private import _connectionPoint, _drawingSceneFromViewRef, \
                     _itemsFromRefs, _propertyValue

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...widgets.window                  import Window
    from ...widgets.graphics.scenes.diagram import DiagramScene


_TOOLS : list[ToolEntry] = []


_X = {"type" : "number", "description" : "X in scene coordinates."}
_Y = {"type" : "number", "description" : "Y in scene coordinates."}

_PROPERTIES_PROP = {
    "type"        : "object",
    "description" : (
        "Optional further properties for the new item, as for "
        "set_properties (for example Rotation, Line Color, Comment)."
    ),
}

_RECT_PROPS = {
    **_VIEW_PARAM["properties"],
    "left"       : {"type" : "number", "description" : "Left edge X."},
    "top"        : {"type" : "number", "description" : "Top edge Y."},
    "width"      : {"type" : "number", "description" : "Width."},
    "height"     : {"type" : "number", "description" : "Height."},
    "properties" : _PROPERTIES_PROP,
}


def _place(
    registry  : RefRegistry,
    arguments : dict[str, Any],
    make      : Any,
) -> str:
    """Create an item with ``make()``, apply ``properties``, add it undoably."""
    scene, err = _drawingSceneFromViewRef(registry, arguments["view"])
    if scene is None:
        return toolError(err or "Invalid view")
    item = make()
    # The item is not in the scene yet, so these changes need no undo.
    for name, value_in in arguments.get("properties", {}).items():
        prop = item.properties.get(name)
        if prop is None:
            return toolError(f"No property {name!r}")
        if isinstance(value_in, str):
            value_in = cleanText(value_in, prop.multiline())
        value, err = _propertyValue(prop.kind(), value_in)
        if err is not None:
            return toolError(f"{name}: {err}")
        prop.setValue(value)
    scene.addItems([item], undoable=True)
    return toolOk(**_details(registry, item))


@aitool(
    description = (
        "Add a port: a named input, output or bidirectional connection of "
        "the diagram. An input port is turned to point right, as the editor "
        "does. Returns its details, including the point where a wire "
        "attaches."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_PARAM["properties"],
            "name"       : {"type" : "string", "description" : "Port name."},
            "direction"  : {
                "type"        : "string",
                "description" : "in, out or bi.",
                "enum"        : ["in", "out", "bi"],
            },
            "x"          : _X,
            "y"          : _Y,
            "properties" : _PROPERTIES_PROP,
        },
        "required"   : ["view", "name", "direction", "x", "y"],
    },
    write = True,
)
@checked
def add_port(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    def make() -> Any:
        from ...widgets.graphics.items.port import PortItem
        direction = Direction(arguments["direction"])
        item = PortItem()
        item.setPos(QPointF(arguments["x"], arguments["y"]))
        item.setName(arguments["name"])
        item.setDirection(direction)
        item.setRotation(180 if direction == Direction.IN else 0)
        return item
    return _place(registry, arguments, make)


@aitool(
    description = (
        "Add a logic gate. Returns its details, including its pins with "
        "their refs and the points where wires attach."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_PARAM["properties"],
            "function"   : {
                "type"        : "string",
                "description" : "buffer, and, or, or xor.",
                "enum"        : ["buffer", "and", "or", "xor"],
            },
            "inputs"     : {
                "type"        : "integer",
                "description" : (
                    "Number of inputs for and, or and xor. Default: 2."
                ),
            },
            "inverted"   : {
                "type"        : "boolean",
                "description" : (
                    "Invert the output: inverter, NAND, NOR or XNOR. "
                    "Default: false."
                ),
            },
            "x"          : _X,
            "y"          : _Y,
            "properties" : _PROPERTIES_PROP,
        },
        "required"   : ["view", "function", "x", "y"],
    },
    write = True,
)
@checked
def add_gate(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    function = arguments["function"]
    inputs   = arguments.get("inputs", 2)
    if function == "buffer":
        if "inputs" in arguments and inputs != 1:
            return toolError("A buffer has one input")
    elif not 2 <= inputs <= 64:
        return toolError("inputs must be between 2 and 64")

    def make() -> Any:
        from ...widgets.graphics.items.gate import AndGateItem, BufGateItem, \
                                                   OrGateItem, XorGateItem
        item : Any
        match function:
            case "buffer" : item = BufGateItem()
            case "and"    : item = AndGateItem(inputs)
            case "or"     : item = OrGateItem(inputs)
            case _        : item = XorGateItem(inputs)
        item.setPos(QPointF(arguments["x"], arguments["y"]))
        if arguments.get("inverted", False):
            item.properties["Output"].setValue("L")
        return item
    return _place(registry, arguments, make)


@aitool(
    description = (
        "Add a net label, which names the wire it touches. Wires with the "
        "same name are one net. Place it on a wire: give x and y on the "
        "wire. A name may carry a bus range, such as data[7:0]."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_PARAM["properties"],
            "name"       : {"type" : "string", "description" : "Net name."},
            "x"          : _X,
            "y"          : _Y,
            "properties" : _PROPERTIES_PROP,
        },
        "required"   : ["view", "name", "x", "y"],
    },
    write = True,
)
@checked
def add_net_label(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    def make() -> Any:
        from ...widgets.graphics.items.net_label import NetLabelItem
        # A net label is a property label: the one called "Name" names the
        # net, and its value is the net's name.
        return NetLabelItem(
            name  = "Name",
            value = arguments["name"],
            pos   = QPointF(arguments["x"], arguments["y"]),
        )
    return _place(registry, arguments, make)


@aitool(
    description = (
        "Add a tap, which takes one signal or a narrower range out of a "
        "bus. Returns its details with both attachment points: "
        "connection_point for the bus side and minor_connection_point for "
        "the tapped signal."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_PARAM["properties"],
            "x"          : _X,
            "y"          : _Y,
            "suffix"     : {
                "type"        : "string",
                "description" : "Which part of the bus, such as [3] or [7:4].",
            },
            "properties" : _PROPERTIES_PROP,
        },
        "required"   : ["view", "x", "y"],
    },
    write = True,
)
@checked
def add_tap(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    def make() -> Any:
        from ...widgets.graphics.items.tap import TapItem
        item = TapItem(QPointF(arguments["x"], arguments["y"]))
        if "suffix" in arguments:
            item.setSuffix(arguments["suffix"])
        return item
    return _place(registry, arguments, make)


@aitool(
    description = "Add a decorative straight line between two points.",
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_PARAM["properties"],
            "x1"         : {"type" : "number", "description" : "Start X."},
            "y1"         : {"type" : "number", "description" : "Start Y."},
            "x2"         : {"type" : "number", "description" : "End X."},
            "y2"         : {"type" : "number", "description" : "End Y."},
            "properties" : _PROPERTIES_PROP,
        },
        "required"   : ["view", "x1", "y1", "x2", "y2"],
    },
    write = True,
)
@checked
def add_line(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    p1 = QPointF(arguments["x1"], arguments["y1"])
    p2 = QPointF(arguments["x2"], arguments["y2"])
    if p1 == p2:
        return toolError("The two points are the same")

    def make() -> Any:
        from ...widgets.graphics.items.line import LineItem
        return LineItem(p1, p2)
    return _place(registry, arguments, make)


def _rectCorners(arguments : dict[str, Any]) -> tuple[QPointF, QPointF] | None:
    if arguments["width"] <= 0.0 or arguments["height"] <= 0.0:
        return None
    p1 = QPointF(arguments["left"], arguments["top"])
    return p1, p1 + QPointF(arguments["width"], arguments["height"])


@aitool(
    description = "Add a decorative rectangle.",
    parameters  = {
        "type"       : "object",
        "properties" : _RECT_PROPS,
        "required"   : ["view", "left", "top", "width", "height"],
    },
    write = True,
)
@checked
def add_rectangle(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    if (corners := _rectCorners(arguments)) is None:
        return toolError("width and height must be positive")

    def make() -> Any:
        from ...widgets.graphics.items.rectangle import RectangleItem
        return RectangleItem(*corners)
    return _place(registry, arguments, make)


@aitool(
    description = "Add a decorative ellipse that fills the given rectangle.",
    parameters  = {
        "type"       : "object",
        "properties" : _RECT_PROPS,
        "required"   : ["view", "left", "top", "width", "height"],
    },
    write = True,
)
@checked
def add_ellipse(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    if (corners := _rectCorners(arguments)) is None:
        return toolError("width and height must be positive")

    def make() -> Any:
        from ...widgets.graphics.items.ellipse import EllipseItem
        return EllipseItem(*corners)
    return _place(registry, arguments, make)


@aitool(
    description = (
        "Add a decorative polyline through a list of points, optionally "
        "closed into a polygon."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_PARAM["properties"],
            "points"     : {
                "type"        : "array",
                "description" : "At least two points, in order.",
                "items"       : {
                    "type"       : "object",
                    "properties" : {"x" : _X, "y" : _Y},
                    "required"   : ["x", "y"],
                },
            },
            "closed"     : {
                "type"        : "boolean",
                "description" : "Join the last point to the first. Default: false.",
            },
            "properties" : _PROPERTIES_PROP,
        },
        "required"   : ["view", "points"],
    },
    write = True,
)
@checked
def add_polyline(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    points : list[QPointF] = []
    for index, point_in in enumerate(arguments["points"]):
        point, err = _point(point_in, f"points[{index}]")
        if point is None:
            return toolError(err or "Invalid point")
        if points and point == points[-1]:
            return toolError(f"points[{index}] repeats the point before it")
        points.append(point)
    if len(points) < 2:
        return toolError("A polyline needs at least two points")

    def make() -> Any:
        from ...widgets.graphics.items.polyline import PolylineItem
        # The polyline sits at its first point, which is its first vertex.
        return PolylineItem(
            pos      = points[0],
            vertices = points[1:],
            closed   = arguments.get("closed", False),
        )
    return _place(registry, arguments, make)


@aitool(
    description = (
        "Add a wire through a list of points. A point is either scene "
        "coordinates or an item ref (a port, pin or tap), which stands for "
        "the point where a wire attaches to it. Each leg should be "
        "horizontal or vertical; prefer coordinates on the 10-unit grid. A "
        "leg that ends on a pin, or on another wire, connects to it. One "
        "undo step."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            **_VIEW_PARAM["properties"],
            "points" : {
                "type"        : "array",
                "description" : (
                    "At least two points, in order. Each is {\"x\", \"y\"} "
                    "or {\"item\": ref}."
                ),
                "items"       : {
                    "type"       : "object",
                    "properties" : {
                        "x"    : _X,
                        "y"    : _Y,
                        "item" : {
                            "type"        : "string",
                            "description" : "Port, pin or tap reference.",
                        },
                    },
                },
            },
        },
        "required"   : ["view", "points"],
    },
    write = True,
)
@checked
def add_wire(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, err = _drawingSceneFromViewRef(registry, arguments["view"])
    if scene is None:
        return toolError(err or "Invalid view")
    points : list[QPointF] = []
    for index, point_in in enumerate(arguments["points"]):
        point, err = _wirePoint(registry, scene, point_in, f"points[{index}]")
        if point is None:
            return toolError(err or "Invalid point")
        if points and point == points[-1]:
            return toolError(f"points[{index}] repeats the point before it")
        points.append(point)
    if len(points) < 2:
        return toolError("A wire needs at least two points")
    with undoMacro(scene.undo_stack, "AI: add wire"):
        for p1, p2 in zip(points, points[1:], strict=False):
            scene.addSegment(QPointF(p1), QPointF(p2), undoable=True)
    scene.netlistChanged.emit()
    return toolOk(legs = len(points) - 1)


def _wirePoint(
    registry : RefRegistry,
    scene    : DiagramScene,
    value    : Any,
    name     : str,
) -> tuple[QPointF | None, str | None]:
    if isinstance(value, dict) and "item" in value:
        if "x" in value or "y" in value:
            return None, f"{name}: give x and y, or item, not both"
        items, err = _itemsFromRefs(registry, scene, [value["item"]])
        if err is not None:
            return None, f"{name}: {err}"
        if (point := _connectionPoint(items[0])) is None:
            return None, f"{name}: a wire cannot attach to that item; " \
                         "use a port, a pin or a tap"
        return QPointF(point["x"], point["y"]), None
    return _point(value, name)
