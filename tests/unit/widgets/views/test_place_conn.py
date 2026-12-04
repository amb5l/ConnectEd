"""Wire placement ends when the wire reaches existing wiring (review §3 #3)."""

# views.diagram and widgets.window import each other. Import the window
# package first, as main() does, or views.diagram fails to import.
import ConnectEd.widgets.window  # noqa: F401

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QPointF

from typeguard import suppress_type_checks

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.segment  import SegmentItem, SegmentPreviewItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene

from ConnectEd.widgets.graphics.views.diagram.interaction.place import \
    DiagramPlaceConnInteraction


class _FakeDiagramView:
    """Just enough of DiagramView for an interaction (see test_polyline_place)."""

    def __init__(self, scene : DiagramScene) -> None:
        self._scene = scene

    def scene(self) -> DiagramScene:
        return self._scene


@pytest.fixture
def scene(connect_ed_app : ConnectEdApp) -> Iterator[DiagramScene]:
    scene = DiagramScene(fresh=False)
    # existing vertical wire for the new wire to end on
    scene.addSegment(QPointF(0, 0), QPointF(0, 200), undoable=True)
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()


def _start(scene : DiagramScene, pos : QPointF) -> DiagramPlaceConnInteraction:
    with suppress_type_checks():
        return DiagramPlaceConnInteraction(_FakeDiagramView(scene), pos)  # type: ignore[arg-type]


def _count(scene : DiagramScene, cls : type) -> int:
    return sum(isinstance(item, cls) for item in scene.items())


def test_wire_ending_on_wire_finishes(scene : DiagramScene) -> None:
    segments = _count(scene, SegmentItem)
    interaction = _start(scene, QPointF(100, 100))
    assert _count(scene, SegmentPreviewItem) == 2

    # click on the existing wire: the new wire joins it and placement ends
    assert interaction.commit(QPointF(0, 100))
    assert interaction.done()
    assert _count(scene, SegmentPreviewItem) == 0
    assert _count(scene, SegmentItem) > segments

    # a later click must not draw from the old points
    after = _count(scene, SegmentItem)
    assert not interaction.commit(QPointF(100, 300))
    assert _count(scene, SegmentItem) == after


def test_wire_in_open_space_continues(scene : DiagramScene) -> None:
    interaction = _start(scene, QPointF(100, 100))

    # click in open space: one segment placed, placement continues
    assert not interaction.commit(QPointF(200, 100))
    assert not interaction.done()
    assert _count(scene, SegmentPreviewItem) == 2

    interaction.cancel()
    assert _count(scene, SegmentPreviewItem) == 0


def test_double_click_in_open_space_finishes(scene : DiagramScene) -> None:
    segments = _count(scene, SegmentItem)
    interaction = _start(scene, QPointF(100, 100))

    # a double-click arrives as a click, then a second commit at the same point
    assert not interaction.commit(QPointF(200, 100))
    assert interaction.commit(QPointF(200, 100))
    assert _count(scene, SegmentPreviewItem) == 0
    assert _count(scene, SegmentItem) == segments + 1, "no zero-length segment"
