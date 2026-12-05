"""Undo of a polyline resize from a grip (review §3 #26)."""

from __future__ import annotations

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QPointF

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.grip      import HandleGripItem, MoveGripItem, \
                                                       ResizeGripItem
from ConnectEd.widgets.graphics.items.polyline  import PolylineItem, PolylineResizeGripItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene

State = tuple[QPointF, list[QPointF]]


@pytest.fixture
def scene(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[DiagramScene]:
    scene = DiagramScene(fresh=False)
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()
    assert qt_exceptions == []


@pytest.fixture
def polyline(scene : DiagramScene) -> PolylineItem:
    item = PolylineItem(
        QPointF(100, 100),
        [QPointF(130, 100), QPointF(160, 170), QPointF(110, 150)],
        fresh = False,
    )
    scene.addItem(item)
    item.setSelected(True)
    return item


def _grips(scene : DiagramScene, item : object) -> dict[str, HandleGripItem]:
    return {
        handle.id().value : grip
        for grip in scene.items()
        if isinstance(grip, HandleGripItem) and grip.item() is item
        and (handle := grip.handle()) is not None
    }


def _state(item : PolylineItem) -> State:
    return (item.pos(), [vertex.pos() for vertex in item.vertices()])


def test_a_polyline_has_its_own_resize_grips(
    scene    : DiagramScene,
    polyline : PolylineItem,
) -> None:
    grips = _grips(scene, polyline)
    assert len(grips) == 9
    for name, grip in grips.items():
        expected = MoveGripItem if name == "Middle Center" else PolylineResizeGripItem
        assert type(grip) is expected, name


def test_other_items_keep_the_plain_resize_grip(scene : DiagramScene) -> None:
    rect = RectangleItem(QPointF(0, 0))
    scene.addItem(rect)
    rect.setSelected(True)
    grips = _grips(scene, rect)
    assert type(grips["Bottom Right"]) is ResizeGripItem
    assert type(grips["Middle Center"]) is MoveGripItem


@pytest.mark.parametrize(("handle", "drag"), [
    ("Bottom Right", QPointF(20, 20)),
    ("Bottom Right", QPointF(7, 13)),     # a scale that does not divide evenly
    ("Top Left",     QPointF(200, 200)),  # past the opposite corner
    ("Middle Right", QPointF(-60, 0)),    # past the left side
    ("Top Center",   QPointF(0, 500)),
])
def test_undo_of_a_grip_resize_restores_the_vertices(
    scene    : DiagramScene,
    polyline : PolylineItem,
    handle   : str,
    drag     : QPointF,
) -> None:
    before = _state(polyline)
    path   = polyline.path()
    scene.editMoveGrip(_grips(scene, polyline)[handle], drag, undoable=True)
    after = _state(polyline)
    assert after != before
    scene.undo()
    assert _state(polyline) == before, "exactly where they were"
    assert polyline.path() == path, "and drawn there"
    scene.redo()
    assert _state(polyline) == after
    scene.undo()
    assert _state(polyline) == before
