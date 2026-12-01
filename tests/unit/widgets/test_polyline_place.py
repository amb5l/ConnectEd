"""Regression: placed polylines must accept mouse hits after placement ends."""

# views.diagram and widgets.window import each other. Import the window
# package first, as main() does, or views.diagram fails to import.
import ConnectEd.widgets.window  # noqa: F401

from PyQt6.QtCore import Qt, QPointF

from typeguard import suppress_type_checks

from ConnectEd.app                             import ConnectEdApp
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene

from ConnectEd.widgets.graphics.views.diagram.interaction.place import \
    DiagramPlacePolylineInteraction


class _FakeDiagramView:
    """Just enough of DiagramView for an interaction.

    A real DiagramView needs the main window (it writes to the status bar).
    The interaction is @checked against DiagramView, so calls on it run under
    suppress_type_checks().
    """

    def __init__(self, scene : DiagramScene) -> None:
        self._scene = scene

    def scene(self) -> DiagramScene:
        return self._scene


def test_polyline_finish_restores_mouse_buttons(
    connect_ed_app : ConnectEdApp,
) -> None:
    view = _FakeDiagramView(DiagramScene(fresh=False))
    p0 = QPointF(0.0, 0.0)
    p1 = QPointF(100.0, 0.0)
    p2 = QPointF(200.0, 0.0)

    with suppress_type_checks():
        interaction = DiagramPlacePolylineInteraction(view, p0)  # type: ignore[arg-type]
        item = interaction._item
        assert item.acceptedMouseButtons() == Qt.MouseButton.NoButton

        interaction.commit(p1)
        interaction.commit(p2)
        interaction.complete(p2)

    assert item.acceptedMouseButtons() != Qt.MouseButton.NoButton


def test_polyline_close_at_origin_restores_mouse_buttons(
    connect_ed_app : ConnectEdApp,
) -> None:
    view = _FakeDiagramView(DiagramScene(fresh=False))
    p0 = QPointF(50.0, 50.0)
    p1 = QPointF(150.0, 50.0)

    with suppress_type_checks():
        interaction = DiagramPlacePolylineInteraction(view, p0)  # type: ignore[arg-type]
        item = interaction._item
        interaction.commit(p1)
        assert interaction.commit(p0)

    assert item.acceptedMouseButtons() != Qt.MouseButton.NoButton
    assert item.closed()
