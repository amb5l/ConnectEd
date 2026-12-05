from __future__ import annotations

from typing import Any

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
