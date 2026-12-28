"""A label follows the pointer, however its item is turned or mirrored
(review December #55)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from collections.abc import Iterator
from pathlib         import Path

from PyQt6.QtCore import QPointF

from typeguard import suppress_type_checks

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import RectHandleId

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.block    import BlockItem
from ConnectEd.widgets.graphics.items.gate     import AndGateItem
from ConnectEd.widgets.graphics.items.label    import LabelItem
from ConnectEd.widgets.graphics.items.port     import PortItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene

from ConnectEd.widgets.graphics.views.diagram.interaction.move import MoveInteraction

START  = QPointF(300, 300)
OFFSET = QPointF( 40, -30)

ORIENTATIONS = [
    (rotation, mirror_h, mirror_v)
    for rotation in (0.0, 30.0, 90.0, 180.0, 270.0)
    for mirror_h in (False, True)
    for mirror_v in (False, True)
]


class _FakeDiagramView:
    """Just enough of DiagramView for an interaction (see test_polyline_place)."""

    def __init__(self, scene : DiagramScene) -> None:
        self._scene = scene

    def scene(self) -> DiagramScene:
        return self._scene


@pytest.fixture
def doc(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[HdlSchematicDiagramDoc]:
    doc = HdlSchematicDiagramDoc("top")
    yield doc
    releaseUndoStacks(doc)
    assert qt_exceptions == []


def _items() -> list[PortItem | AndGateItem | BlockItem]:
    port = PortItem()
    port.setName("clk")
    gate = AndGateItem()
    gate.setReference("G1")
    block = BlockItem(QPointF(0, 0), QPointF(100, 100))
    block.setReference("U1")
    return [port, gate, block]


def _place(
    scene       : DiagramScene,
    item        : PortItem | AndGateItem | BlockItem,
    orientation : tuple[float, bool, bool]
) -> LabelItem:
    """Add an item, turned and mirrored, and return its label."""
    rotation, mirror_h, mirror_v = orientation
    item.setPos(START)
    item.setRotation(rotation)
    item.setMirrorH(mirror_h)
    item.setMirrorV(mirror_v)
    scene.addItems([item], undoable=True)
    return item.labelItems()[0]


def _drag(scene : DiagramScene, label : LabelItem) -> MoveInteraction:
    """Start to drag a label, in two steps."""
    with suppress_type_checks():
        interaction = MoveInteraction(
            _FakeDiagramView(scene), [label], START, False  # type: ignore[arg-type]
        )
    interaction.update(START + OFFSET / 2)
    interaction.update(START + OFFSET)
    return interaction


def _near(a : QPointF, b : QPointF) -> bool:
    return (a - b).manhattanLength() < 1e-6


@pytest.mark.parametrize("orientation", ORIENTATIONS)
@pytest.mark.parametrize("which", [0, 1, 2], ids=["port", "gate", "block"])
def test_a_label_follows_the_pointer(
    doc         : HdlSchematicDiagramDoc,
    which       : int,
    orientation : tuple[float, bool, bool]
) -> None:
    scene  = doc._object
    label  = _place(scene, _items()[which], orientation)
    before = label.scenePos()
    drag   = _drag(scene, label)
    assert _near(label.scenePos(), before + OFFSET), "preview"
    drag.commit(START + OFFSET)
    assert _near(label.scenePos(), before + OFFSET), "drop"
    scene.undo_stack.undo()
    assert _near(label.scenePos(), before), "undo"
    scene.undo_stack.redo()
    assert _near(label.scenePos(), before + OFFSET), "redo"


def test_cancelling_puts_a_label_back(doc : HdlSchematicDiagramDoc) -> None:
    scene  = doc._object
    label  = _place(scene, _items()[1], (90.0, True, False))
    before = label.pos()
    _drag(scene, label).cancel()
    assert label.pos() == before


@pytest.mark.parametrize("orientation", ORIENTATIONS)
def test_a_labels_centre_handle_moves_it_the_same_way(
    doc : HdlSchematicDiagramDoc, orientation : tuple[float, bool, bool]
) -> None:
    label  = _place(doc._object, _items()[1], orientation)
    before = label.scenePos()
    grip   = label.getHandle(RectHandleId.MIDDLE_CENTER).grip()
    grip.moveBy(OFFSET.x(), OFFSET.y())
    assert _near(label.scenePos(), before + OFFSET)


def test_a_moved_label_is_in_the_same_place_when_reopened(
    doc : HdlSchematicDiagramDoc, tmp_path : Path
) -> None:
    scene = doc._object
    label = _place(scene, _items()[1], (90.0, True, False))
    _drag(scene, label).commit(START + OFFSET)
    path = str(tmp_path / "top.sch.hdl.ce")
    assert doc.save(path)
    loaded = HdlSchematicDiagramDoc.load(path)
    assert loaded is not None
    [gate] = [i for i in loaded._object.items() if isinstance(i, AndGateItem)]
    assert _near(gate.labelItems()[0].scenePos(), label.scenePos())
    releaseUndoStacks(loaded)
