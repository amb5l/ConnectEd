"""An item placed or pasted with a pin on a wire is connected to it at once, as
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

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.gate      import AndGateItem
from ConnectEd.widgets.graphics.items.node      import fixedNodes
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.tap       import TapItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene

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

    path = str(tmp_path / "top.sch.hdl.ce")
    assert doc.save(path)
    loaded = HdlSchematicDiagramDoc.load(path)
    assert loaded is not None
    assert _netlist(loaded._object) == after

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
