"""An item that is put down with a pin on a wire is connected to it at once, as
it is when the file is reopened (review December #39)."""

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
from ConnectEd.widgets.graphics.items.node      import fixedNodes
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.segment   import SegmentItem
from ConnectEd.widgets.graphics.items.tap       import TapItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene

from ConnectEd.widgets.graphics.views.diagram.interaction.move import \
    MoveBlockPinsInteraction, MoveInteraction

from ConnectEd.widgets.graphics.views.diagram.interaction.place import \
    DiagramPlacePortInteraction

Netlist = list[tuple[str, list[tuple[float, float]]]]


def _netlist(scene : DiagramScene) -> Netlist:
    """Each net's name (empty if it has none), and where its nodes are."""
    return sorted(
        (
            str(net.name or ""),
            sorted(
                (node.scenePos().x(), node.scenePos().y())
                for number in net.subnets
                for node in scene.netlist.subnets()[number].nodes
            ),
        )
        for net in scene.netlist.nets().values()
    )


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
    """A port, clk, at (0,0), wired to (200,0) and on down to (200,100)."""
    doc   = HdlSchematicDiagramDoc("top")
    scene = doc._object
    port  = PortItem()
    port.setName("clk")
    scene.addItems([port], undoable=True)
    scene.addSegment(port.node(), QPointF(200, 0), undoable=True)
    scene.addSegment(QPointF(200, 0), QPointF(200, 100), undoable=True)
    yield doc
    releaseUndoStacks(doc)
    assert qt_exceptions == []


def _onto(item : QGraphicsItem, pos : QPointF) -> QGraphicsItem:
    """Move an item so that its first connection node is at ``pos``."""
    item.setPos(item.pos() + pos - fixedNodes(item)[0].scenePos())
    return item


def _port() -> PortItem:
    """Named as the wire's own port: a net with two names keeps either one."""
    port = PortItem()
    port.setName("clk")
    return port


def _block() -> BlockItem:
    block = BlockItem(QPointF(0, 0), QPointF(100, 100))
    pin   = BlockPinItem(block)
    pin.setName("a")
    pin.setLoc(EdgeLoc(Edge.LEFT, 50.0))
    return block


def _assertSameWhenReopened(doc : HdlSchematicDiagramDoc, tmp_path : Path) -> None:
    path = str(tmp_path / "top.sch.hdl.ce")
    assert doc.save(path)
    loaded = HdlSchematicDiagramDoc.load(path)
    assert loaded is not None
    assert _netlist(loaded._object) == _netlist(doc._object)


@pytest.mark.parametrize("pos", [
    QPointF(100, 0), QPointF(200, 0), QPointF(200, 100),
], ids=["middle", "corner", "end"])
@pytest.mark.parametrize("make", [_port, TapItem, lambda : AndGateItem(2), _block],
                         ids=["port", "tap", "gate", "block"])
@pytest.mark.parametrize("paste", [False, True], ids=["place", "paste"])
def test_it_connects(
    doc      : HdlSchematicDiagramDoc,
    make     : Callable[[], QGraphicsItem],
    pos      : QPointF,
    paste    : bool,
    tmp_path : Path,
) -> None:
    scene  = doc._object
    before = _netlist(scene)
    index  = scene.undo_stack.index()
    item   = _onto(make(), pos)

    add = scene.addPasted if paste else scene.addItems
    add([item], undoable=True)

    after = _netlist(scene)
    node  = fixedNodes(item)[0]
    clk   = scene.netlist.nodeSubnet(node)
    assert clk is not None, "the pin is on a net"
    assert QPointF(0, 0) in [n.scenePos() for n in clk.nodes], "the wire's"

    _assertSameWhenReopened(doc, tmp_path)

    assert scene.undo_stack.index() == index + 1, "one undo step"
    scene.undo_stack.undo()
    assert _netlist(scene) == before
    scene.undo_stack.redo()
    assert _netlist(scene) == after


def test_a_block_pin_added_on_a_wire_connects(doc : HdlSchematicDiagramDoc) -> None:
    scene = doc._object
    block = BlockItem(QPointF(200, -60), QPointF(300, 150))
    scene.addItems([block], undoable=True)
    before = _netlist(scene)
    index  = scene.undo_stack.index()
    pin = BlockPinItem()
    pin.setName("a")
    pin.setParentItem(block)
    pin.setLoc(EdgeLoc(Edge.LEFT, 0.0))
    offset = 50.0 - pin.node().scenePos().y()
    pin.setParentItem(None)
    block.moveBy(200 - 190, 0)  # a pin's node is outside its block's edge
    pin.setLoc(EdgeLoc(Edge.LEFT, offset))

    scene.addBlockPin(block, pin, undoable=True)
    assert pin.node().scenePos() == QPointF(200, 50)
    assert pin.node().degree() == 2

    assert scene.undo_stack.index() == index + 1, "one undo step"
    scene.undo_stack.undo()
    assert _netlist(scene) == before


def test_placing_with_the_mouse_connects(doc : HdlSchematicDiagramDoc) -> None:
    scene = doc._object
    port  = _port()
    with suppress_type_checks():
        interaction = DiagramPlacePortInteraction(
            _FakeDiagramView(scene), QPointF(500, 500), port  # type: ignore[arg-type]
        )
        assert interaction.commit(QPointF(100, 0))
    assert port.node().scenePos() == QPointF(100, 0)
    assert port.node().degree() == 2


def test_an_item_clear_of_the_wires_is_not_connected(doc : HdlSchematicDiagramDoc) -> None:
    scene  = doc._object
    before = _netlist(scene)
    port   = _port()
    port.setPos(100, 300)
    scene.addItems([port], undoable=True)
    assert port.node().degree() == 0
    assert _netlist(scene) == before


def _drag(scene : DiagramScene, port : PortItem, offset : QPointF, slide : bool) -> None:
    with suppress_type_checks():
        interaction = MoveInteraction(
            _FakeDiagramView(scene), [port], QPointF(0, 0), slide  # type: ignore[arg-type]
        )
        interaction.update(offset / 2)
        assert interaction.commit(offset)


def _setPos(scene : DiagramScene, port : PortItem, offset : QPointF) -> None:
    pos = port.pos() + offset
    with undoMacro(scene.undo_stack, "position"):
        for name, value in (("X", pos.x()), ("Y", pos.y())):
            scene.editProperty(port, port.properties[name], value=value, undoable=True)


def _slide(scene : DiagramScene, port : PortItem, offset : QPointF) -> None:
    _drag(scene, port, offset, slide=True)


def _move(scene : DiagramScene, port : PortItem, offset : QPointF) -> None:
    _drag(scene, port, offset, slide=False)


def _moveItems(scene : DiagramScene, port : PortItem, offset : QPointF) -> None:
    """As the move_items tool does."""
    scene.editMove([port], offset, undoable=True)


MOVES = {
    "slide"      : _slide,
    "move"       : _move,
    "move_items" : _moveItems,
    "properties" : _setPos,
}


@pytest.mark.parametrize("wired", [False, True], ids=["bare", "wired"])
@pytest.mark.parametrize("pos", [
    QPointF(100, 0), QPointF(200, 0), QPointF(200, 50), QPointF(200, 100),
], ids=["middle", "corner", "side", "end"])
@pytest.mark.parametrize("how", MOVES)
def test_moving_onto_a_wire_connects(
    doc      : HdlSchematicDiagramDoc,
    how      : str,
    pos      : QPointF,
    wired    : bool,
    tmp_path : Path,
) -> None:
    scene = doc._object
    port  = _port()
    port.setPos(100, 300)
    scene.addItems([port], undoable=True)
    if wired:
        scene.addSegment(port.node(), QPointF(0, 300), undoable=True)
    before = _netlist(scene)
    index  = scene.undo_stack.index()

    MOVES[how](scene, port, pos - QPointF(100, 300))

    after = _netlist(scene)
    assert port.node().scenePos() == pos
    clk = scene.netlist.nodeSubnet(port.node())
    assert clk is not None and QPointF(0, 0) in [n.scenePos() for n in clk.nodes]
    _assertSameWhenReopened(doc, tmp_path)

    assert scene.undo_stack.index() == index + 1, "one undo step"
    scene.undo_stack.undo()
    assert _netlist(scene) == before
    scene.undo_stack.redo()
    assert _netlist(scene) == after


@pytest.mark.parametrize("to", [
    QPointF(100, 0), QPointF(200, 0), QPointF(200, 50), QPointF(200, 100),
], ids=["along", "corner", "past the corner", "far end"])
@pytest.mark.parametrize("how", MOVES)
def test_moving_a_port_along_its_own_wire(
    doc      : HdlSchematicDiagramDoc,
    how      : str,
    to       : QPointF,
    tmp_path : Path,
) -> None:
    """Its own wire is then on top of the one it lands on, or has no length."""
    scene  = doc._object
    before = _netlist(scene)
    port   = next(item for item in scene.items() if isinstance(item, PortItem))
    MOVES[how](scene, port, to)
    after  = _netlist(scene)
    assert port.node().degree() > 0
    drawn = [item for item in scene.items() if isinstance(item, SegmentItem)]
    assert len(drawn) == len(scene.netlist.segments()), "no wire is left out"
    assert all(wire.sceneLine().length() > 0 for wire in drawn)
    _assertSameWhenReopened(doc, tmp_path)
    scene.undo_stack.undo()
    assert _netlist(scene) == before
    scene.undo_stack.redo()
    assert _netlist(scene) == after


@pytest.mark.parametrize("group", [False, True], ids=["in place", "about a point"])
def test_rotating_onto_a_wire_connects(
    doc      : HdlSchematicDiagramDoc,
    group    : bool,
    tmp_path : Path,
) -> None:
    scene = doc._object
    block = _block()
    scene.addItems([block], undoable=True)
    pin   = fixedNodes(block)[0]
    # Find where the pin goes, then start from where that is on the wire.
    about = block.scenePos() if group else None
    scene.editRotateCW([block], about, undoable=True)
    landed = pin.scenePos()
    scene.undo_stack.undo()
    block.moveBy(200 - landed.x(), 50 - landed.y())
    before = _netlist(scene)
    index  = scene.undo_stack.index()

    scene.editRotateCW([block], block.scenePos() if group else None, undoable=True)

    assert pin.scenePos() == QPointF(200, 50)
    assert pin.degree() == 2
    _assertSameWhenReopened(doc, tmp_path)
    assert scene.undo_stack.index() == index + 1, "one undo step"
    scene.undo_stack.undo()
    assert _netlist(scene) == before


@pytest.mark.parametrize("slide", [False, True], ids=["move", "slide"])
def test_moving_a_block_pin_onto_a_wire_connects(
    doc      : HdlSchematicDiagramDoc,
    slide    : bool,
    tmp_path : Path,
) -> None:
    scene = doc._object
    block = BlockItem(QPointF(210, -200), QPointF(300, 200))
    pin   = BlockPinItem(block)
    pin.setName("a")
    pin.setLoc(EdgeLoc(Edge.LEFT, 20.0))
    scene.addItems([block], undoable=True)
    assert pin.node().degree() == 0
    with suppress_type_checks():
        interaction = MoveBlockPinsInteraction(
            _FakeDiagramView(scene), block, [pin], slide  # type: ignore[arg-type]
        )
        assert interaction.commit(QPointF(210, 50))
    assert pin.node().scenePos() == QPointF(200, 50)
    assert pin.node().degree() == 2
    _assertSameWhenReopened(doc, tmp_path)


def test_resizing_a_block_onto_a_wire_connects_its_pin(
    doc      : HdlSchematicDiagramDoc,
    tmp_path : Path,
) -> None:
    scene = doc._object
    block = BlockItem(QPointF(260, 0), QPointF(400, 100))
    pin   = BlockPinItem(block)
    pin.setName("a")
    pin.setLoc(EdgeLoc(Edge.LEFT, 50.0))
    scene.addItems([block], undoable=True)
    before = _netlist(scene)
    grip   = block.getHandle("Middle Left").grip()
    scene.editMoveGrip(grip, QPointF(-50, 0), undoable=True)
    assert pin.node().scenePos() == QPointF(200, 50)
    assert pin.node().degree() == 2
    _assertSameWhenReopened(doc, tmp_path)
    scene.undo_stack.undo()
    assert _netlist(scene) == before


def test_a_new_name_is_still_one_undo_step(doc : HdlSchematicDiagramDoc) -> None:
    scene = doc._object
    port  = next(item for item in scene.items() if isinstance(item, PortItem))
    index = scene.undo_stack.index()
    scene.editProperty(port, port.properties["Name"], value="rst", undoable=True)
    assert scene.undo_stack.index() == index + 1
    assert port.node().degree() == 1


@pytest.mark.parametrize("other", ["wire", "port", "corner"])
def test_a_wire_stretched_across_a_node_connects(
    doc      : HdlSchematicDiagramDoc,
    other    : str,
    tmp_path : Path,
) -> None:
    """The move_items tool stretches the wires of what it moves. One that then
    ran over the end of another wire, a pin or a corner was not connected
    there until the file was reopened (found after review December #39)."""
    scene = doc._object
    port  = PortItem()
    port.setName("a")
    port.setPos(0, 400)
    scene.addItems([port], undoable=True)
    scene.addSegment(port.node(), QPointF(100, 400), undoable=True)
    target = QPointF(300, 400)
    if other == "port":
        pin = PortItem()
        pin.setName("b")
        pin.setPos(target)
        scene.addItems([pin], undoable=True)
    else:
        scene.addSegment(target, QPointF(300, 600), undoable=True)
        if other == "corner":
            scene.addSegment(target, QPointF(320, 300), undoable=True)
    before = _netlist(scene)
    index  = scene.undo_stack.index()

    scene.editMove([port], QPointF(500, 0), undoable=True)

    subnet = scene.netlist.nodeSubnet(port.node())
    assert subnet is not None
    assert target in [node.scenePos() for node in subnet.nodes]
    _assertSameWhenReopened(doc, tmp_path)
    assert scene.undo_stack.index() == index + 1, "one undo step"
    after = _netlist(scene)
    scene.undo_stack.undo()
    assert _netlist(scene) == before
    scene.undo_stack.redo()
    assert _netlist(scene) == after
