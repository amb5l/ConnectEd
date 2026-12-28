"""Rotated lines and polylines: they turn without an error, are saved, and
their handles follow the pointer (follows review December #56)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from collections.abc import Iterator
from pathlib         import Path

from PyQt6.QtCore import QPointF

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import LineHandleId, RectHandleId

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.line     import LineItem
from ConnectEd.widgets.graphics.items.polyline import PolylineItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene

ROTATIONS = [0.0, 30.0, 90.0, 180.0, 270.0]
P1, P2    = LineHandleId.P1, LineHandleId.P2
OFFSET    = QPointF(30, -20)
OPPOSITE  = {
    RectHandleId.TOP_LEFT      : RectHandleId.BOTTOM_RIGHT,
    RectHandleId.TOP_CENTER    : RectHandleId.BOTTOM_CENTER,
    RectHandleId.TOP_RIGHT     : RectHandleId.BOTTOM_LEFT,
    RectHandleId.MIDDLE_LEFT   : RectHandleId.MIDDLE_RIGHT,
    RectHandleId.MIDDLE_RIGHT  : RectHandleId.MIDDLE_LEFT,
    RectHandleId.BOTTOM_LEFT   : RectHandleId.TOP_RIGHT,
    RectHandleId.BOTTOM_CENTER : RectHandleId.TOP_CENTER,
    RectHandleId.BOTTOM_RIGHT  : RectHandleId.TOP_LEFT,
}


@pytest.fixture
def doc(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[HdlSchematicDiagramDoc]:
    doc = HdlSchematicDiagramDoc("top")
    yield doc
    releaseUndoStacks(doc)
    assert qt_exceptions == []


@pytest.fixture
def scene(doc : HdlSchematicDiagramDoc) -> DiagramScene:
    return doc._object


def _near(a : QPointF, b : QPointF) -> bool:
    return (a - b).manhattanLength() < 1e-6


def _ends(line : LineItem) -> list[QPointF]:
    """Where the line is drawn, checking that its handles are there."""
    ends = [line.mapToScene(p) for p in (line.line().p1(), line.line().p2())]
    for id, end in zip((P1, P2), ends, strict=True):
        assert _near(line.getHandle(id).scenePos(), end)
    return ends


def _corners(polyline : PolylineItem) -> list[QPointF]:
    return [vertex.scenePos() for vertex in polyline.vertices()]


def _same(a : list[QPointF], b : list[QPointF]) -> bool:
    return len(a) == len(b) and all(map(_near, a, b))


def _polyline(rotation : float = 0.0) -> PolylineItem:
    item = PolylineItem(
        QPointF(300, 300),
        [QPointF(330, 300), QPointF(360, 370), QPointF(260, 350)],
        fresh = False
    )
    item.setRotation(rotation)
    return item


# --- lines --------------------------------------------------------------------

def test_a_line_turns_about_its_first_end(scene : DiagramScene) -> None:
    line = LineItem(QPointF(100, 100), QPointF(200, 100))
    scene.addItems([line], undoable=True)
    scene.editRotateCW(line, undoable=True)
    assert _same(_ends(line), [QPointF(100, 100), QPointF(100, 200)])
    assert line.properties["Rotation"].value() == 90.0
    scene.undo_stack.undo()
    assert _same(_ends(line), [QPointF(100, 100), QPointF(200, 100)])


@pytest.mark.parametrize("rotation", ROTATIONS)
@pytest.mark.parametrize("end", [0, 1], ids=["P1", "P2"])
def test_a_lines_end_follows_the_pointer(
    scene : DiagramScene, end : int, rotation : float
) -> None:
    line = LineItem(QPointF(100, 100), QPointF(200, 130))
    line.setRotation(rotation)
    scene.addItems([line], undoable=True)
    before    = _ends(line)
    want      = list(before)
    want[end] = want[end] + OFFSET
    scene.editMoveGrip(line.getHandle((P1, P2)[end]).grip(), OFFSET, undoable=True)
    assert _same(_ends(line), want)
    scene.undo_stack.undo()
    assert _same(_ends(line), before)
    scene.undo_stack.redo()
    assert _same(_ends(line), want)


# --- polylines ----------------------------------------------------------------

@pytest.mark.parametrize("mirror", [False, True])
@pytest.mark.parametrize("rotation", ROTATIONS)
@pytest.mark.parametrize("id", OPPOSITE, ids=lambda id: id.value)
def test_a_polylines_handle_follows_the_pointer(
    scene    : DiagramScene,
    id       : RectHandleId,
    rotation : float,
    mirror   : bool
) -> None:
    item = _polyline(rotation)
    item.setMirrorH(mirror)
    scene.addItems([item], undoable=True)
    corner, opposite = item.getHandle(id), item.getHandle(OPPOSITE[id])
    x = -20 if "Left" in id.value else 20 if "Right"  in id.value else 0
    y = -10 if "Top"  in id.value else 10 if "Bottom" in id.value else 0
    d = item.mapToScene(QPointF(x, y)) - item.mapToScene(QPointF(0, 0))
    start, fixed, before = corner.scenePos(), opposite.scenePos(), _corners(item)
    scene.editMoveGrip(corner.grip(), d, undoable=True)
    assert _near(corner.scenePos(), start + d)
    assert _near(opposite.scenePos(), fixed)
    scene.undo_stack.undo()
    assert _same(_corners(item), before)


@pytest.mark.parametrize("id, distance", [
    (RectHandleId.MIDDLE_RIGHT,   95.0),  # to the least size
    (RectHandleId.MIDDLE_RIGHT,  180.0),  # past the other side
    (RectHandleId.MIDDLE_LEFT,    95.0),
    (RectHandleId.MIDDLE_LEFT,   180.0),
])
def test_a_polylines_other_side_stays_put_when_reached(
    scene : DiagramScene, id : RectHandleId, distance : float
) -> None:
    item = _polyline(90.0)
    scene.addItems([item], undoable=True)
    fixed = item.getHandle(OPPOSITE[id]).scenePos()
    x = -distance if id is RectHandleId.MIDDLE_RIGHT else distance
    d = item.mapToScene(QPointF(x, 0)) - item.mapToScene(QPointF(0, 0))
    item.getHandle(id).grip().moveBy(d.x(), d.y())
    now = id if distance > 100 else OPPOSITE[id]
    assert _near(item.getHandle(now).scenePos(), fixed)
    assert item.rect().width() == pytest.approx(80.0 if distance > 100 else 10.0)


def test_a_flat_polyline_is_not_moved_by_a_drag_across_it(scene : DiagramScene) -> None:
    """It has no height to change."""
    item = PolylineItem(QPointF(0, 0), [QPointF(50, 0), QPointF(100, 0)], fresh=False)
    scene.addItems([item], undoable=True)
    item.getHandle(RectHandleId.BOTTOM_RIGHT).grip().moveBy(20, 30)
    assert _same(_corners(item), [QPointF(0, 0), QPointF(60, 0), QPointF(120, 0)])


@pytest.mark.parametrize("rotation", ROTATIONS)
@pytest.mark.parametrize("index", [0, 1])
def test_a_vertex_follows_the_pointer(
    scene : DiagramScene, index : int, rotation : float
) -> None:
    item = _polyline(rotation)
    scene.addItems([item], undoable=True)
    before = _corners(item)
    item.vertex(index).moveBy(OFFSET.x(), OFFSET.y())
    # the first one moves the whole polyline
    want = [
        p + OFFSET if index in (0, i) else p for i, p in enumerate(before)
    ]
    assert _same(_corners(item), want)


# --- saving and copying -------------------------------------------------------

def test_turned_lines_are_saved_and_copied(
    doc : HdlSchematicDiagramDoc, scene : DiagramScene, tmp_path : Path
) -> None:
    line = LineItem(QPointF(100, 100), QPointF(200, 130))
    line.setRotation(90.0)
    item = _polyline(90.0)
    scene.addItems([line, item], undoable=True)
    assert _same(_ends(line.clone()), _ends(line))
    assert _same(_corners(item.clone()), _corners(item))
    path = str(tmp_path / "top.sch.hdl.ce")
    assert doc.save(path)
    loaded = HdlSchematicDiagramDoc.load(path)
    assert loaded is not None
    items = loaded._object.items()
    [line2] = [i for i in items if isinstance(i, LineItem)]
    [item2] = [i for i in items if isinstance(i, PolylineItem)]
    assert _same(_ends(line2), _ends(line))
    assert _same(_corners(item2), _corners(item))
    releaseUndoStacks(loaded)


def test_an_unturned_line_is_saved_as_before(
    doc : HdlSchematicDiagramDoc, scene : DiagramScene, tmp_path : Path
) -> None:
    scene.addItems([LineItem(QPointF(0, 0), QPointF(50, 0))], undoable=True)
    path = tmp_path / "top.sch.hdl.ce"
    assert doc.save(str(path))
    assert '<Line X1="0" Y1="0" X2="50" Y2="0"/>' in path.read_text(encoding="utf-8")
