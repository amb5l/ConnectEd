"""How a net gets its name (doc/NET_NAMES.md; review December #40, #44, #45)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import itertools
import pytest

from collections.abc import Iterator
from pathlib         import Path

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QApplication

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import Direction, Edge, NetKind

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.segment   import SegmentItem
from ConnectEd.widgets.graphics.items.tap       import TapItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene

from ConnectEd.widgets.graphics.scenes.diagram.cmd.edit.pin import CmdEditPortPin


@pytest.fixture
def doc(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[HdlSchematicDiagramDoc]:
    QApplication.processEvents()  # let scenes of earlier tests report first
    doc = HdlSchematicDiagramDoc("top")
    yield doc
    releaseUndoStacks(doc)
    assert qt_exceptions == []


@pytest.fixture
def scene(doc : HdlSchematicDiagramDoc) -> DiagramScene:
    return doc._object


def _port(
    scene     : DiagramScene,
    name      : str,
    x         : float,
    y         : float,
    direction : Direction = Direction.IN
) -> PortItem:
    port = PortItem()
    port.setName(name)
    port.setDirection(direction)
    port.setPos(x, y)
    scene.addItems([port], undoable=True)
    return port


def _label(scene : DiagramScene, value : str, x : float, y : float) -> NetLabelItem:
    label = NetLabelItem(name="Name", value=value, pos=QPointF(x, y))
    scene.addItems([label], undoable=True)
    return label


def _block(
    scene : DiagramScene, reference : str, pin_name : str, x : float, y : float
) -> tuple[BlockItem, BlockPinItem]:
    block = BlockItem()
    block.setReference(reference)
    block.setPos(x, y)
    pin = BlockPinItem()
    pin.setName(pin_name)
    pin.setLocEdge(Edge.LEFT)
    pin.setLocOffset(50.0)
    pin.setParentItem(block)
    scene.addItems([block], undoable=True)
    return block, pin


def _wire(scene : DiagramScene, x1 : float, y1 : float, x2 : float, y2 : float) -> None:
    scene.addSegment(QPointF(x1, y1), QPointF(x2, y2), undoable=True)


def _wirePin(scene : DiagramScene, pin : BlockPinItem | PortItem) -> None:
    end = pin.node().scenePos() + QPointF(-100, 0)
    scene.addSegment(pin.node(), end, undoable=True)


def _names(scene : DiagramScene) -> list[str | None]:
    return sorted(
        (net.name for net in scene.netlist.nets().values()),
        key=lambda name : (name is None, name or ""),
    )


def _nets(scene : DiagramScene) -> list[tuple[str, str | None, int]]:
    return sorted(
        (net.name or "", net.suffix, len(net.subnets))
        for net in scene.netlist.nets().values()
    )


def _assertMatchesReload(doc : HdlSchematicDiagramDoc, tmp_path : Path) -> None:
    path = tmp_path / "names.dsn"
    assert doc.save(str(path))
    reopened = HdlSchematicDiagramDoc.load(str(path))
    assert reopened is not None
    try:
        assert _nets(reopened._object) == _nets(doc._object)
    finally:
        releaseUndoStacks(reopened)


# -- precedence ------------------------------------------------------------

def test_the_order_of_precedence(scene : DiagramScene) -> None:
    """Each source is added below the last in rank order, worst first, with
    names that alphabetical order would settle the other way."""
    _wire(scene, 0, 0, 1000, 0)
    _, pin = _block(scene, "A", "a", 2000, 500)
    scene.addSegment(pin.node(), QPointF(0, 0), undoable=True)
    assert _names(scene) == ["A_a"]
    _port(scene, "b_out", 100, 0, Direction.OUT)
    assert _names(scene) == ["b_out"]
    _port(scene, "c_bidir", 200, 0, Direction.BI)
    assert _names(scene) == ["c_bidir"]
    _port(scene, "d_in", 300, 0, Direction.IN)
    assert _names(scene) == ["d_in"]
    # a tap, whose bus is named by a port
    tap = TapItem(QPointF(400, 0) - TapItem().minorNode().pos())
    bus = tap.pos()
    _wire(scene, bus.x(), bus.y(), bus.x(), bus.y() - 300)
    _port(scene, "e_bus[7:0]", bus.x(), bus.y() - 300)
    scene.addItems([tap], undoable=True)
    assert _names(scene) == ["e_bus"], "the tapped wire joins the bus's net"
    _label(scene, "f_label", 700, 0)
    assert _names(scene) == ["e_bus", "f_label"]


@pytest.mark.parametrize("order", list(itertools.permutations(["b", "a", "c"])))
def test_ties_are_settled_alphabetically(scene : DiagramScene, order : tuple[str, ...]) -> None:
    _wire(scene, 0, 0, 1000, 0)
    for index, name in enumerate(order):
        _port(scene, name, 100 * index, 0)
    assert _names(scene) == ["a"]
    for index, name in enumerate(order):
        _label(scene, name.upper(), 100 * index + 550, 0)
    assert _names(scene) == ["A"]


def test_pins_are_ordered_by_reference_first(scene : DiagramScene) -> None:
    _wire(scene, 0, 0, 1000, 0)
    for reference, y in (("U10", 300), ("U1", 600)):
        _, pin = _block(scene, reference, "q", 2000, y)
        scene.addSegment(pin.node(), QPointF(0, 0), undoable=True)
    assert _names(scene) == ["U1_q"]


# -- conflicts -------------------------------------------------------------

def _warnings(caplog : pytest.LogCaptureFixture) -> list[str]:
    QApplication.processEvents()
    found = [r.message for r in caplog.records if "more than one name" in r.message]
    caplog.clear()
    return found


def test_a_conflict_is_reported_once(
    scene : DiagramScene, caplog : pytest.LogCaptureFixture
) -> None:
    _wire(scene, 0, 0, 1000, 0)
    _port(scene, "a", 0, 0)
    label = _label(scene, "x", 500, 0)
    assert _warnings(caplog) == [
        "A net has more than one name: 'x' (net label), 'a' (input port). "
        "'x' is used."
    ]
    _port(scene, "a", 1000, 0, Direction.OUT)
    assert _warnings(caplog) == [], "the same names in conflict"
    label.setValue("a")
    assert _warnings(caplog) == []
    label.setValue("x")
    assert len(_warnings(caplog)) == 1, "it was resolved, and came back"


def test_pins_members_and_blanks_do_not_conflict(
    scene : DiagramScene, caplog : pytest.LogCaptureFixture
) -> None:
    _wire(scene, 0, 0, 1000, 0)
    for reference, y in (("U1", 300), ("U2", 600)):
        _, pin = _block(scene, reference, "q", 2000, y)
        scene.addSegment(pin.node(), QPointF(0, 0), undoable=True)
    _port(scene, "data[7:0]", 0, 0)
    _port(scene, "data[3]", 1000, 0)
    _port(scene, "", 500, 0)
    assert _warnings(caplog) == []


def test_loading_reports_only_the_final_conflict(
    doc : HdlSchematicDiagramDoc, tmp_path : Path, caplog : pytest.LogCaptureFixture
) -> None:
    scene = doc._object
    _wire(scene, 0, 0, 1000, 0)
    for index, name in enumerate("cab"):
        _port(scene, name, 500 * index, 0)
    _label(scene, "x", 250, 0)
    assert len(_warnings(caplog)) == 1
    path = tmp_path / "conflict.dsn"
    assert doc.save(str(path))
    reopened = HdlSchematicDiagramDoc.load(str(path))
    assert reopened is not None
    try:
        (message,) = _warnings(caplog)
        assert "'x' (net label), 'a' (input port), 'b'" in message
    finally:
        releaseUndoStacks(reopened)


def test_a_losing_label_moved_away_takes_its_range_with_it(scene : DiagramScene) -> None:
    _wire(scene, 0, 0, 1000, 0)
    _label(scene, "a", 200, 0)
    label  = _label(scene, "b[7:0]", 600, 0)
    (net,) = scene.netlist.nets().values()
    assert (net.name, net.suffix) == ("a", None), "a scalar and a bus disagree"
    label.setPos(600, 500)
    (net,) = scene.netlist.nets().values()
    assert (net.name, net.suffix) == ("a", "")


# -- blank names -----------------------------------------------------------

def test_blank_references_do_not_join_nets(
    doc : HdlSchematicDiagramDoc, tmp_path : Path
) -> None:
    """Both were on one net named _clk (review December #44)."""
    scene = doc._object
    for y in (0, 1000):
        _wirePin(scene, _block(scene, "", "clk", 1000, y)[1])
    assert _names(scene) == [None, None]
    _assertMatchesReload(doc, tmp_path)


@pytest.mark.parametrize(("reference", "pin"), [("U1", ""), ("U1", "[7:0]"), (" ", "q")])
def test_half_a_pin_name_is_ignored(scene : DiagramScene, reference : str, pin : str) -> None:
    _wirePin(scene, _block(scene, reference, pin, 1000, 0)[1])
    assert _names(scene) == [None]


def test_blank_labels_and_ports_are_ignored(scene : DiagramScene) -> None:
    _wire(scene, 0, 0, 1000, 0)
    _port(scene, "", 0, 0)
    _label(scene, "", 500, 0)
    assert _names(scene) == [None]
    _port(scene, "q", 1000, 0, Direction.OUT)
    assert _names(scene) == ["q"]


def test_a_range_counts_without_a_name(scene : DiagramScene) -> None:
    _wirePin(scene, _block(scene, "", "d[7:0]", 1000, 0)[1])
    (wire,) = [item for item in scene.items() if isinstance(item, SegmentItem)]
    assert _names(scene) == [None]
    assert wire.netKind() == NetKind.VECTOR


# -- renaming --------------------------------------------------------------

def test_renaming_a_port_renames_its_net(
    doc : HdlSchematicDiagramDoc, tmp_path : Path
) -> None:
    scene = doc._object
    port  = _port(scene, "clk", 0, 0)
    _wirePin(scene, port)
    changes : list[None] = []
    scene.netlistChanged.connect(lambda: changes.append(None))
    scene.undo_stack.push(CmdEditPortPin(scene, port, "rst", port.direction()))
    assert _names(scene) == ["rst"]
    assert changes
    _assertMatchesReload(doc, tmp_path)
    scene.undo_stack.undo()
    assert _names(scene) == ["clk"]
    scene.undo_stack.redo()
    assert _names(scene) == ["rst"]


def test_renaming_a_pin_or_reference_renames_its_net(
    doc : HdlSchematicDiagramDoc, tmp_path : Path
) -> None:
    scene      = doc._object
    block, pin = _block(scene, "U1", "q", 1000, 0)
    _wirePin(scene, pin)
    pin.setName("z")
    assert _names(scene) == ["U1_z"]
    block.setReference("U2")
    assert _names(scene) == ["U2_z"]
    _assertMatchesReload(doc, tmp_path)
    block.setReference("")
    assert _names(scene) == [None]


def test_a_port_that_changes_direction_is_ranked_again(scene : DiagramScene) -> None:
    _wire(scene, 0, 0, 1000, 0)
    _port(scene, "b", 0, 0, Direction.IN)
    port = _port(scene, "a", 1000, 0, Direction.OUT)
    assert _names(scene) == ["b"]
    port.setDirection(Direction.IN)
    assert _names(scene) == ["a"]


def test_renaming_updates_the_nets_left_and_joined(scene : DiagramScene) -> None:
    """The other wire on a net is drawn as a bus only while the net is one."""
    bus    = _port(scene, "data[7:0]", 0, 0)
    scalar = _port(scene, "data", 0, 500)
    _wirePin(scene, bus)
    _wirePin(scene, scalar)
    (wire,) = scalar.node().segments()
    assert _names(scene) == ["data"]
    bus.setName("other[7:0]")
    assert _nets(scene) == [("data", "", 1), ("other", "7:0", 1)]
    assert wire.netKind() == NetKind.SCALAR
    bus.setName("data[7:0]")
    assert _nets(scene) == [("data", "7:0", 2)]
    assert wire.netKind() == NetKind.VECTOR


def test_renaming_a_bus_renames_what_is_tapped_from_it(scene : DiagramScene) -> None:
    port = _port(scene, "data[7:0]", 0, 0)
    _wire(scene, 0, 0, 0, 500)
    tap = TapItem(QPointF(0, 300))
    scene.addItems([tap], undoable=True)
    end = tap.minorNode().scenePos() + QPointF(300, 0)
    scene.addSegment(tap.minorNode(), end, undoable=True)
    assert _nets(scene) == [("data", "7:0", 2)]
    port.setName("addr[7:0]")
    assert _nets(scene) == [("addr", "7:0", 2)]


# -- labels that a wire passes over (review December #75) ------------------

@pytest.mark.parametrize("undoable", (True, False))
@pytest.mark.parametrize("label_x", (150, 250, 350))
@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
def test_a_label_passed_over_by_a_move_does_not_name_the_net(
    doc      : HdlSchematicDiagramDoc,
    tmp_path : Path,
    order    : tuple[int, ...],
    label_x  : float,
    undoable : bool,
) -> None:
    """The link between a port and a tap that are on each other is stretched
    while only one of them has moved."""
    scene = doc._object
    port  = _port(scene, "z", 200, 0)
    tap   = TapItem()
    tap.setPos(200, 0)
    scene.addItems([tap], undoable=True)
    label = _label(scene, "c", label_x, 0)
    items = [port, tap, label]
    assert _names(scene) == ["z"]
    scene.editMove([items[i] for i in order], QPointF(100, 0), undoable=undoable)
    assert _names(scene) == ["z"]
    if undoable:
        scene.undo()
        assert _names(scene) == ["z"]
        scene.redo()
        assert _names(scene) == ["z"]
    _assertMatchesReload(doc, tmp_path)


def test_a_wire_that_stretches_onto_a_label_takes_its_name(
    doc : HdlSchematicDiagramDoc, tmp_path : Path
) -> None:
    """And loses it when it leaves, though the label has not moved."""
    scene = doc._object
    first = _port(scene, "p1", 0, 0)
    last  = _port(scene, "p2", 0, 300)
    scene.addSegment(first.node(), last.node(), undoable=True)
    label = _label(scene, "c", 200, 200)
    assert _names(scene) == ["p1"]
    changes = []
    scene.netlistChanged.connect(lambda: changes.append(_names(scene)))
    scene.editMove([first, last], QPointF(200, 0), slide=True, undoable=True)
    assert _names(scene) == ["c"] and changes, "and the Netlist window is told"
    _assertMatchesReload(doc, tmp_path)
    changes.clear()
    scene.undo()
    assert _names(scene) == ["p1"] and changes
    assert label.pos() == QPointF(200, 200)
    _assertMatchesReload(doc, tmp_path)
