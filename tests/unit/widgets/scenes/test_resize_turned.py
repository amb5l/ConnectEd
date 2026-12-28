"""A handle follows the pointer, and the opposite side stays where it is,
however the item is turned or mirrored (review December #56)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QPointF

from ConnectEd.app        import ConnectEdApp
from ConnectEd.core.defs  import PITCH
from ConnectEd.core.types import Edge, EdgeLoc, RectHandleId

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.ellipse   import EllipseItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene

Item = RectangleItem | EllipseItem | BlockItem

ORIENTATIONS = [
    (rotation, mirror_h, mirror_v)
    for rotation in (0.0, 30.0, 90.0, 180.0, 270.0)
    for mirror_h in (False, True)
    for mirror_v in (False, True)
]
# Each handle, the one opposite, and which way it goes in the item's own frame
HANDLES = {
    RectHandleId.TOP_LEFT      : (RectHandleId.BOTTOM_RIGHT  , -1, -1),
    RectHandleId.TOP_CENTER    : (RectHandleId.BOTTOM_CENTER ,  0, -1),
    RectHandleId.TOP_RIGHT     : (RectHandleId.BOTTOM_LEFT   ,  1, -1),
    RectHandleId.MIDDLE_LEFT   : (RectHandleId.MIDDLE_RIGHT  , -1,  0),
    RectHandleId.MIDDLE_RIGHT  : (RectHandleId.MIDDLE_LEFT   ,  1,  0),
    RectHandleId.BOTTOM_LEFT   : (RectHandleId.TOP_RIGHT     , -1,  1),
    RectHandleId.BOTTOM_CENTER : (RectHandleId.TOP_CENTER    ,  0,  1),
    RectHandleId.BOTTOM_RIGHT  : (RectHandleId.TOP_LEFT      ,  1,  1),
}


@pytest.fixture
def scene(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[DiagramScene]:
    scene = DiagramScene(fresh=False)
    yield scene
    scene.undo_stack.clear()
    assert qt_exceptions == []


def _add(
    scene       : DiagramScene,
    cls         : type[Item],
    orientation : tuple[float, bool, bool] = (0.0, False, False)
) -> Item:
    item = cls(QPointF(300, 300), QPointF(420, 380))
    item.setRotation(orientation[0])
    item.setMirrorH(orientation[1])
    item.setMirrorV(orientation[2])
    scene.addItems([item], undoable=True)
    return item


def _at(item : Item, id : RectHandleId) -> QPointF:
    return item.getHandle(id).scenePos()


def _corners(item : Item) -> list[QPointF]:
    return [_at(item, id) for id in HANDLES]


def _along(item : Item, x : float, y : float) -> QPointF:
    """An offset in the item's own directions, as one in the scene."""
    return item.mapToScene(QPointF(x, y)) - item.mapToScene(QPointF(0, 0))


def _near(a : QPointF, b : QPointF) -> bool:
    return (a - b).manhattanLength() < 1e-6


@pytest.mark.parametrize("cls", [RectangleItem, EllipseItem, BlockItem])
@pytest.mark.parametrize("orientation", ORIENTATIONS)
def test_a_handle_follows_the_pointer(
    scene       : DiagramScene,
    orientation : tuple[float, bool, bool],
    cls         : type[Item]
) -> None:
    item = _add(scene, cls, orientation)
    for id, (opposite, x, y) in HANDLES.items():
        before = _corners(item)
        start, fixed = _at(item, id), _at(item, opposite)
        size   = item.width(), item.height()
        offset = _along(item, 30 * x, 20 * y)
        scene.editMoveGrip(item.getHandle(id).grip(), offset, undoable=True)
        assert _near(_at(item, id), start + offset), f"{id}: not at the pointer"
        assert _near(_at(item, opposite), fixed), f"{id}: the other side moved"
        assert item.width()  == pytest.approx(size[0] + 30 * abs(x))
        assert item.height() == pytest.approx(size[1] + 20 * abs(y))
        after = _corners(item)
        scene.undo_stack.undo()
        assert all(map(_near, _corners(item), before)), f"{id}: undo"
        scene.undo_stack.redo()
        assert all(map(_near, _corners(item), after)), f"{id}: redo"


@pytest.mark.parametrize("orientation", ORIENTATIONS)
def test_a_side_only_moves_square_to_itself(
    scene : DiagramScene, orientation : tuple[float, bool, bool]
) -> None:
    """Pointer movement along a side is ignored."""
    item   = _add(scene, RectangleItem, orientation)
    before = _corners(item)
    item.getHandle(RectHandleId.MIDDLE_RIGHT).grip().moveBy(
        *(lambda d: (d.x(), d.y()))(_along(item, 0, 50))
    )
    assert all(map(_near, _corners(item), before))


@pytest.mark.parametrize("orientation", ORIENTATIONS)
@pytest.mark.parametrize("distance, width", [
    (-115.0, float(PITCH)),  # nearly at the other side: the least size
    (-125.0, float(PITCH)),  # just past it
    (-200.0, 80.0),          # well past it: the item is on the other side
])
def test_the_other_side_stays_put_when_reached(
    scene       : DiagramScene,
    distance    : float,
    width       : float,
    orientation : tuple[float, bool, bool]
) -> None:
    for id in (RectHandleId.MIDDLE_RIGHT, RectHandleId.MIDDLE_LEFT):
        item  = _add(scene, RectangleItem, orientation)
        right = id is RectHandleId.MIDDLE_RIGHT
        fixed = _at(item, HANDLES[id][0])
        d     = _along(item, distance if right else -distance, 0)
        item.getHandle(id).grip().moveBy(d.x(), d.y())
        assert item.width() == pytest.approx(width)
        crossed = distance < -120
        assert _near(_at(item, id if crossed else HANDLES[id][0]), fixed)


@pytest.mark.parametrize("orientation", ORIENTATIONS)
def test_a_turned_blocks_pins_stay_put(
    scene : DiagramScene, orientation : tuple[float, bool, bool]
) -> None:
    block = BlockItem(QPointF(300, 300), QPointF(420, 380))
    pins  = []
    for edge in (Edge.LEFT, Edge.RIGHT, Edge.TOP, Edge.BOTTOM):
        pin = BlockPinItem(block)
        pin.setLoc(EdgeLoc(edge, 40.0))
        pins.append(pin)
    block.setRotation(orientation[0])
    block.setMirrorH(orientation[1])
    block.setMirrorV(orientation[2])
    scene.addItems([block], undoable=True)
    left, _right, top, bottom = pins
    before = [pin.scenePos() for pin in pins]
    d = _along(block, -30, 0)
    block.getHandle(RectHandleId.MIDDLE_LEFT).grip().moveBy(d.x(), d.y())
    for pin, spos in zip(pins, before, strict=True):
        assert _near(pin.scenePos(), spos + d if pin is left else spos)
    # A side stops at the last pin on the sides next to it.
    d = _along(block, 500, 0)
    block.getHandle(RectHandleId.MIDDLE_LEFT).grip().moveBy(d.x(), d.y())
    assert top.loc().offset == bottom.loc().offset == pytest.approx(0.0)
    assert block.width() == pytest.approx(80.0)
