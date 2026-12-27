"""Two pins on each other are connected, for as long as they touch (review
December #42)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from collections.abc import Callable, Iterator
from pathlib         import Path

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QGraphicsItem

from typeguard import suppress_type_checks

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import Edge, EdgeLoc
from ConnectEd.core.undo    import undoMacro

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.gate      import AndGateItem
from ConnectEd.widgets.graphics.items.node      import FixedNodeItem, fixedNodes
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.segment   import SegmentItem
from ConnectEd.widgets.graphics.items.tap       import TapItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene

from ConnectEd.widgets.graphics.views.diagram.interaction.move import \
    MoveBlockPinsInteraction, MoveInteraction

HERE = QPointF(500, 500)
Nets = list[tuple[str, list[tuple[float, float]]]]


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


def _onto(item : QGraphicsItem, pos : QPointF, index : int = 0) -> QGraphicsItem:
    """Move an item so that one of its connection nodes is at ``pos``."""
    item.setPos(item.pos() + pos - fixedNodes(item)[index].scenePos())
    return item


def _port(name : str = "clk") -> PortItem:
    port = PortItem()
    port.setName(name)
    return port


def _block(edge : Edge = Edge.LEFT, pins : int = 1, reference : str = "U1") -> BlockItem:
    block = BlockItem(QPointF(0, 0), QPointF(100, 100))
    block.setReference(reference)
    for index in range(pins):
        pin = BlockPinItem(block)
        pin.setName(f"p{index}")
        pin.setLoc(EdgeLoc(edge, 20.0 * (index + 1)))
    return block


def _place(scene : DiagramScene, item : QGraphicsItem, pos : QPointF = HERE) -> FixedNodeItem:
    scene.addItems([_onto(item, pos)], undoable=True)
    return fixedNodes(item)[0]


def _nets(scene : DiagramScene) -> Nets:
    return sorted(
        (
            str(net.name or ""),
            sorted(
                (round(node.scenePos().x(), 3), round(node.scenePos().y(), 3))
                for number in net.subnets
                for node in scene.netlist.subnets()[number].nodes
            ),
        )
        for net in scene.netlist.nets().values()
    )


def _joined(scene : DiagramScene, node1 : FixedNodeItem, node2 : FixedNodeItem) -> bool:
    subnet = scene.netlist.nodeSubnet(node1)
    return subnet is not None and subnet is scene.netlist.nodeSubnet(node2)


def _wires(scene : DiagramScene) -> list[SegmentItem]:
    """What is drawn, which never includes a link."""
    return [
        item for item in scene.items()
        if isinstance(item, SegmentItem) and item.isVisible()
    ]


def _assertUndoes(scene : DiagramScene, before : Nets) -> None:
    """The last undo step does everything since ``before``, both ways."""
    after = _nets(scene)
    scene.undo_stack.undo()
    assert _nets(scene) == before
    scene.undo_stack.redo()
    assert _nets(scene) == after


def _assertSameWhenReopened(doc : HdlSchematicDiagramDoc, tmp_path : Path) -> None:
    path = str(tmp_path / "top.sch.hdl.ce")
    assert doc.save(path)
    loaded = HdlSchematicDiagramDoc.load(path)
    assert loaded is not None
    assert _nets(loaded._object) == _nets(doc._object)
    assert len(_wires(loaded._object)) == len(_wires(doc._object))


# -- connecting ------------------------------------------------------------

@pytest.mark.parametrize("make", [_port, TapItem, lambda : AndGateItem(2), _block],
                         ids=["port", "tap", "gate", "block"])
@pytest.mark.parametrize("paste", [False, True], ids=["place", "paste"])
def test_a_pin_put_on_a_pin_connects(
    doc      : HdlSchematicDiagramDoc,
    make     : Callable[[], QGraphicsItem],
    paste    : bool,
    tmp_path : Path,
) -> None:
    scene  = doc._object
    port   = _place(scene, _port())
    before = _nets(scene)
    item   = _onto(make(), HERE)
    (scene.addPasted if paste else scene.addItems)([item], undoable=True)
    assert _joined(scene, port, fixedNodes(item)[0])
    assert [name for name, _ in _nets(scene)] == ["clk"]
    assert _wires(scene) == [], "nothing is drawn for it"
    _assertUndoes(scene, before)
    _assertSameWhenReopened(doc, tmp_path)


def _drag(scene : DiagramScene, item : QGraphicsItem, offset : QPointF, slide : bool) -> None:
    with suppress_type_checks():
        interaction = MoveInteraction(
            _FakeDiagramView(scene), [item], QPointF(0, 0), slide  # type: ignore[arg-type]
        )
        interaction.update(offset / 2)
        interaction.update(offset)
        assert interaction.commit(offset)


def _setPos(scene : DiagramScene, item : QGraphicsItem, offset : QPointF) -> None:
    pos = item.pos() + offset
    with undoMacro(scene.undo_stack, "position"):
        for name, value in (("X", pos.x()), ("Y", pos.y())):
            scene.editProperty(item, item.properties[name], value=value, undoable=True)


def _slide(scene : DiagramScene, item : QGraphicsItem, offset : QPointF) -> None:
    _drag(scene, item, offset, slide=True)


def _move(scene : DiagramScene, item : QGraphicsItem, offset : QPointF) -> None:
    _drag(scene, item, offset, slide=False)


def _moveItems(scene : DiagramScene, item : QGraphicsItem, offset : QPointF) -> None:
    """As the move_items tool does."""
    scene.editMove([item], offset, undoable=True)


MOVES = {
    "slide"      : _slide,
    "move"       : _move,
    "move_items" : _moveItems,
    "properties" : _setPos,
}


@pytest.mark.parametrize("by", [QPointF(0, 100), QPointF(100, 0), QPointF(70, 30)],
                         ids=["down", "across", "both"])
@pytest.mark.parametrize("how", MOVES)
def test_blocks_connect_side_by_side_and_come_apart(
    doc      : HdlSchematicDiagramDoc,
    how      : str,
    by       : QPointF,
    tmp_path : Path,
) -> None:
    """Three pins of one block on three of another. Slide keeps them joined if
    they part the way they point. On the way down, the wires would overlap."""
    scene = doc._object
    left  = _block(Edge.RIGHT, 3, "U1")
    right = _block(Edge.LEFT, 3, "U2")
    _place(scene, left)
    _place(scene, right, HERE + by)
    before = _nets(scene)
    MOVES[how](scene, right, -by)
    names = ["U1_p0", "U1_p1", "U1_p2"]
    assert [(name, len(points)) for name, points in _nets(scene)] \
        == [(name, 2) for name in names]
    _assertUndoes(scene, before)
    _assertSameWhenReopened(doc, tmp_path)

    before = _nets(scene)
    MOVES[how](scene, right, by)
    if how == "slide" and by.x() > 0:
        assert [name for name, _ in _nets(scene)] == names, "three nets still"
        assert all(
            wire.isOrthogonal() for wire in _wires(scene)
        ) and len(_wires(scene)) >= 3
    else:
        assert _nets(scene) == [], "apart, with nothing joined"
        assert _wires(scene) == []
    _assertUndoes(scene, before)
    _assertSameWhenReopened(doc, tmp_path)


def test_rotating_onto_a_pin_connects(doc : HdlSchematicDiagramDoc) -> None:
    scene = doc._object
    block = _block()
    pin   = _place(scene, block)
    scene.editRotateCW([block], undoable=True)
    landed = pin.scenePos()
    scene.undo_stack.undo()
    port   = _place(scene, _port(), landed)
    before = _nets(scene)
    scene.editRotateCW([block], undoable=True)
    assert _joined(scene, port, pin)
    _assertUndoes(scene, before)
    scene.editRotateCCW([block], undoable=True)
    assert not _joined(scene, port, pin)


@pytest.mark.parametrize("slide", [False, True], ids=["move", "slide"])
def test_moving_a_block_pin_onto_and_off_a_pin(
    doc : HdlSchematicDiagramDoc, slide : bool
) -> None:
    scene = doc._object
    block = BlockItem(QPointF(210, -200), QPointF(300, 200))
    item  = BlockPinItem(block)
    item.setLoc(EdgeLoc(Edge.LEFT, 20.0))
    scene.addItems([block], undoable=True)
    port = _place(scene, _port(), QPointF(200, 50))
    for y, joined in ((50, True), (100, False)):
        before = _nets(scene)
        with suppress_type_checks():
            interaction = MoveBlockPinsInteraction(
                _FakeDiagramView(scene), block, [item], slide  # type: ignore[arg-type]
            )
            assert interaction.commit(QPointF(210, y))
        assert item.node().scenePos() == QPointF(200, y)
        assert _joined(scene, port, item.node()) == joined
        assert _wires(scene) == []
        _assertUndoes(scene, before)


def test_resizing_a_block_takes_its_pin_off_a_pin(doc : HdlSchematicDiagramDoc) -> None:
    scene = doc._object
    block = _block()
    pin   = _place(scene, block)
    port  = _place(scene, _port())
    assert _joined(scene, port, pin)
    before = _nets(scene)
    scene.editMoveGrip(block.getHandle("Middle Left").grip(), QPointF(-50, 0), undoable=True)
    assert not _joined(scene, port, pin)
    assert _wires(scene) == []
    _assertUndoes(scene, before)


@pytest.mark.parametrize("slide", [False, True], ids=["move", "slide"])
def test_pins_that_move_together_stay_connected(
    doc : HdlSchematicDiagramDoc, slide : bool, tmp_path : Path
) -> None:
    scene = doc._object
    items = [_port(), _block()]
    nodes = [_place(scene, item) for item in items]
    before = _nets(scene)
    with suppress_type_checks():
        interaction = MoveInteraction(
            _FakeDiagramView(scene), items, QPointF(0, 0), slide  # type: ignore[arg-type]
        )
        interaction.update(QPointF(20, 0))
        assert interaction.commit(QPointF(40, 30))
    assert _joined(scene, *nodes)
    _assertUndoes(scene, before)
    _assertSameWhenReopened(doc, tmp_path)


def test_a_cancelled_drag_leaves_them_connected(doc : HdlSchematicDiagramDoc) -> None:
    scene  = doc._object
    port   = _port()
    nodes  = [_place(scene, port), _place(scene, _block())]
    before = _nets(scene)
    with suppress_type_checks():
        interaction = MoveInteraction(
            _FakeDiagramView(scene), [port], QPointF(0, 0), True  # type: ignore[arg-type]
        )
        interaction.update(QPointF(50, 50))
        interaction.cancel()
    assert _joined(scene, *nodes)
    assert _nets(scene) == before
    assert _wires(scene) == []


# -- with wires ------------------------------------------------------------

@pytest.mark.parametrize("which", [0, 1], ids=["first", "second"])
def test_a_wire_stays_on_the_pin_that_is_left(
    doc : HdlSchematicDiagramDoc, which : int, tmp_path : Path
) -> None:
    """Whichever of the two pins it was drawn to."""
    scene = doc._object
    items = [_port("a"), _port("b")]
    nodes = [_place(scene, item) for item in items]
    scene.addSegment(HERE, HERE + QPointF(0, 200), undoable=True)
    before = _nets(scene)
    assert len(before) == 1
    scene.editDelete([items[which]], undoable=True)
    ((name, points),) = _nets(scene)
    assert (name, len(points)) == ("ba"[which], 2)
    assert nodes[1 - which].degree() == 1
    _assertUndoes(scene, before)
    _assertSameWhenReopened(doc, tmp_path)


def test_a_pin_on_a_wire_end_that_is_on_a_pin(
    doc : HdlSchematicDiagramDoc, tmp_path : Path
) -> None:
    scene = doc._object
    port  = _place(scene, _port())
    scene.addSegment(port, HERE + QPointF(0, 200), undoable=True)
    pin   = _place(scene, _block())
    assert _joined(scene, port, pin)
    assert len(_wires(scene)) == 1
    _assertSameWhenReopened(doc, tmp_path)


def test_a_wire_is_not_drawn_twice(doc : HdlSchematicDiagramDoc) -> None:
    """From one pin of a pair, and then from the other."""
    scene = doc._object
    nodes = [_place(scene, _port()), _place(scene, _port())]
    for node in nodes:
        scene.addSegment(node, HERE + QPointF(0, 200), undoable=True)
    assert len(_wires(scene)) == 1


def test_three_pins(doc : HdlSchematicDiagramDoc, tmp_path : Path) -> None:
    """Taking one away leaves the other two connected."""
    scene = doc._object
    items = [_port(), _port(), _port()]
    nodes = [_place(scene, item) for item in items]
    _assertSameWhenReopened(doc, tmp_path)
    scene.editMove([items[0]], QPointF(100, 0), undoable=True)
    assert _joined(scene, nodes[1], nodes[2])
    assert not _joined(scene, nodes[0], nodes[1])
    scene.undo_stack.undo()
    scene.editDelete([items[1]], undoable=True)
    assert _joined(scene, nodes[0], nodes[2])


def test_a_link_cannot_be_selected(doc : HdlSchematicDiagramDoc) -> None:
    scene = doc._object
    nodes = [_place(scene, _port()), _place(scene, _port())]
    scene.editSelectAll()
    assert not any(isinstance(item, SegmentItem) for item in scene.selectedItems())
    scene.clearSelection()
    assert not any(isinstance(item, SegmentItem) for item in scene.items(HERE))
    assert _joined(scene, *nodes)


# -- sliding apart ---------------------------------------------------------

def _pair(scene : DiagramScene, pins : int = 3) -> tuple[BlockItem, BlockItem]:
    """Two blocks side by side, joined pin to pin."""
    left  = _block(Edge.RIGHT, pins, "U1")
    right = _block(Edge.LEFT, pins, "U2")
    _place(scene, left)
    _place(scene, right)
    assert len(_nets(scene)) == pins
    return left, right


@pytest.mark.parametrize("dx", [-250, -100, -10, 0, 10, 20, 30, 40, 100, 250])
@pytest.mark.parametrize("dy", [-100, -20, 0, 10, 50, 200])
def test_sliding_apart_never_joins_two_nets(
    doc : HdlSchematicDiagramDoc, dx : int, dy : int, tmp_path : Path
) -> None:
    """Each pin is still on its own partner, or on whatever it landed on."""
    scene  = doc._object
    left, right = _pair(scene)
    before = _nets(scene)
    if (dx, dy) == (0, 0):
        return
    _drag(scene, right, QPointF(dx, dy), slide=True)
    ours, theirs = fixedNodes(left), fixedNodes(right)
    for i, node in enumerate(ours):
        for other in ours[i + 1:]:
            assert not _joined(scene, node, other)
        for j, other in enumerate(theirs):
            landed = node.scenePos() == other.scenePos()
            assert not _joined(scene, node, other) or i == j or landed
    if dx > 0 and (dy == 0 or dx >= 100):
        assert all(_joined(scene, *pair) for pair in zip(ours, theirs, strict=True))
    if dx <= 0:
        assert _wires(scene) == []
    _assertUndoes(scene, before)
    _assertSameWhenReopened(doc, tmp_path)


def test_a_slide_that_would_bend_on_a_wire_disconnects(doc : HdlSchematicDiagramDoc) -> None:
    scene = doc._object
    left, right = _pair(scene, 1)
    x = HERE.x() + 50  # where the bend goes
    scene.addSegment(QPointF(x, HERE.y() - 100), QPointF(x, HERE.y() + 200), undoable=True)
    _drag(scene, right, QPointF(100, 50), slide=True)
    assert not _joined(scene, fixedNodes(left)[0], fixedNodes(right)[0])
    assert len(_wires(scene)) == 1


@pytest.mark.parametrize("by", [QPointF(100, 0), QPointF(100, 50), QPointF(0, 50)])
def test_sliding_a_pin_off_a_wired_pair(
    doc : HdlSchematicDiagramDoc, by : QPointF, tmp_path : Path
) -> None:
    """A wire, straight or not, that was on either of the two pins."""
    scene = doc._object
    left, right = _pair(scene, 1)
    scene.addSegment(fixedNodes(right)[0], HERE + QPointF(0, 200), undoable=True)
    scene.addSegment(fixedNodes(left)[0], HERE + QPointF(-30, -200), undoable=True)
    before = _nets(scene)
    _drag(scene, right, by, slide=True)
    _assertUndoes(scene, before)
    _assertSameWhenReopened(doc, tmp_path)


def test_three_pins_slide_apart_with_one_wire(doc : HdlSchematicDiagramDoc) -> None:
    scene = doc._object
    left, right = _pair(scene, 1)
    port = _place(scene, _port())
    _drag(scene, right, QPointF(100, 0), slide=True)
    assert len(_wires(scene)) == 1
    assert _joined(scene, port, fixedNodes(left)[0])
    assert _joined(scene, port, fixedNodes(right)[0])


def test_sliding_a_block_pin_round_the_edge(doc : HdlSchematicDiagramDoc) -> None:
    scene = doc._object
    left, right = _pair(scene, 1)
    pin  = next(item for item in right.childItems() if isinstance(item, BlockPinItem))
    with suppress_type_checks():
        interaction = MoveBlockPinsInteraction(
            _FakeDiagramView(scene), right, [pin], True  # type: ignore[arg-type]
        )
        rect = right.sceneBoundingRect()
        assert interaction.commit(QPointF(rect.right(), rect.center().y()))
    assert not _joined(scene, fixedNodes(left)[0], pin.node())
    assert _wires(scene) == []
