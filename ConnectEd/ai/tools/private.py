from __future__ import annotations

from typing import Any
from enum   import Enum

from ..refs import RefRegistry

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...widgets.window                  import Window
    from ...widgets.graphics.scenes.diagram import DiagramScene
    from ...widgets.graphics.views.diagram  import DiagramView


def _activeDiagramView(
    window : Window,
) -> tuple[DiagramView | None, str | None]:
    """The diagram view in the active subwindow, or the reason there is none."""
    mdi_area = window.mdiArea()
    if mdi_area is None:
        return None, "No MDI area"
    active_subwindow = mdi_area.activeSubWindow()
    if active_subwindow is None:
        return None, "No active subwindow"
    view = active_subwindow.widget()
    if view is None:
        return None, "No view in subwindow"
    from ...widgets.graphics.views.diagram import DiagramView
    if not isinstance(view, DiagramView):
        return None, "Not a diagram view"
    from ...widgets.graphics.scenes.diagram import DiagramScene
    if not isinstance(view.scene(), DiagramScene):
        return None, "Not a diagram scene"
    return view, None


def _viewFields(registry : RefRegistry, view : DiagramView) -> dict[str, Any]:
    """What a tool reports about a diagram view: its ref, kind and name."""
    scene = view.scene()
    return {
        "ref"  : registry.issue("view", view),
        "kind" : view.__class__.__name__.replace("View", ""),
        "name" : scene.name() if scene is not None else "",
    }


def _sceneFromViewRef(
    registry : RefRegistry,
    view     : str,
) -> tuple[DiagramScene | None, str | None]:
    drawing_view = registry.resolve(view, kind="view")
    if drawing_view is None:
        return None, f"Unknown or stale view: {view!r}"
    from ...widgets.graphics.views.diagram import DiagramView
    if not isinstance(drawing_view, DiagramView):
        return None, "Ref is not a diagram view"
    scene = drawing_view.scene()
    if scene is None:
        return None, "No scene in view"
    from ...widgets.graphics.scenes.diagram import DiagramScene
    if not isinstance(scene, DiagramScene):
        return None, "Not a diagram scene"
    return scene, None


def _drawingSceneFromViewRef(
    registry : RefRegistry,
    view     : str,
) -> tuple[DiagramScene | None, str | None]:
    return _sceneFromViewRef(registry, view)


def _itemsFromRefs(
    registry : RefRegistry,
    scene    : DiagramScene,
    refs     : list[Any],
) -> tuple[list[Any], str | None]:
    """The items in ``scene`` that ``refs`` name, or the reason one is not."""
    items : list[Any] = []
    for ref in refs:
        if not isinstance(ref, str):
            return [], "Each item must be an item reference string"
        item = registry.resolve(ref, kind="item")
        # A deleted item keeps its ref, so undo can bring it back; until
        # then it is in no scene.
        if item is None or item.scene() is not scene:
            return [], f"Unknown or stale item: {ref!r}"
        if item not in items:
            items.append(item)
    return items, None


def _jsonValue(value : Any) -> Any:
    """A property value in the form tools report it and accept it back."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    from ...core.utils import val2str
    return val2str(value)


def _propertyValue(kind : Any, value : Any) -> tuple[Any, str | None]:
    """``value`` (from JSON) as a value of the property kind ``kind``.

    Accepts what ``_jsonValue`` produces: numbers and booleans as they are,
    and the text form of everything else (``"in"``, ``"Top Left"``,
    ``"#FF0000"``). Null means "no value" where the kind allows it.
    """
    from ...core.utils import str2val
    types = kind.types()
    if value is None:
        if type(None) in types:
            return None, None
        return None, f"a {kind.value} cannot be null"
    if isinstance(value, bool):
        if bool in types:
            return value, None
    elif isinstance(value, (int, float)):
        if float in types:
            return float(value), None
        if int in types and float(value).is_integer():
            return int(value), None
    elif isinstance(value, str):
        if str in types:
            return value, None
        for typ in types:
            if typ is type(None):
                continue
            if typ is bool:
                if value in ("True", "False"):
                    return value == "True", None
                continue
            try:
                return str2val(value, typ.__name__), None
            except (ValueError, KeyError, TypeError):
                pass
            # The add tools take "right" where the property reads "Right".
            if isinstance(typ, type) and issubclass(typ, Enum):
                for member in typ:
                    if str(member.value).lower() == value.strip().lower():
                        return member, None
    return None, f"{value!r} is not a valid {kind.value}"


def _connectionPoint(item : Any) -> dict[str, float] | None:
    """Where a wire attaches to a port, pin or tap, in scene coordinates."""
    from ...widgets.graphics.items.port_pin import PortPinMixin
    from ...widgets.graphics.items.tap      import TapItem
    if isinstance(item, PortPinMixin):
        pos = item.node().scenePos()
    elif isinstance(item, TapItem):
        pos = item.majorNode().scenePos()
    else:
        return None
    return {"x" : pos.x(), "y" : pos.y()}


def _itemKind(item : Any) -> str:
    return str(item.settingsName()) if hasattr(item, "settingsName") \
        else type(item).__name__.replace("Item", "")
