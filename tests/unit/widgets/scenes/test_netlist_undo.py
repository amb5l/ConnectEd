"""Undo and redo restore the netlist exactly, and the netlist on screen is the
one in the file (review December #38, #39, #41)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import random
import pytest

from collections.abc import Iterator
from pathlib         import Path

from PyQt6.QtCore import QPointF

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import Direction

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.node     import NodeItem
from ConnectEd.widgets.graphics.items.port     import PortItem
from ConnectEd.widgets.graphics.items.segment  import SegmentItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene

from ConnectEd.widgets.graphics.scenes.diagram.cmd.edit.pin import CmdEditPortPin

Point = tuple[float, float]
Wires = list[list[Point]]
Nets  = list[tuple[list[Point], str | None, str | None]]


def _at(node : NodeItem | None) -> Point:
    assert node is not None
    return node.scenePos().x(), node.scenePos().y()


def _state(scene : DiagramScene) -> tuple[Wires, Nets]:
    """The wires drawn, and which points are connected, with the net's name and
    range. Also checks that the two agree."""
    drawn = [item for item in scene.items() if isinstance(item, SegmentItem)]
    assert set(drawn) == set(scene.netlist.segments()), "wires and netlist agree"
    for wire in drawn:
        line = wire.sceneLine()
        assert [_at(wire.node1()), _at(wire.node2())] \
            == [(line.x1(), line.y1()), (line.x2(), line.y2())]
    for node in scene.netlist.nodes():
        assert node.scene() is scene, "no node is left in the netlist alone"
    return (
        sorted(sorted([_at(wire.node1()), _at(wire.node2())]) for wire in drawn),
        sorted(
            (
                (
                    sorted(_at(node) for node in subnet.nodes),
                    subnet.net and subnet.net.name,
                    subnet.net and subnet.net.suffix,
                )
                for subnet in scene.netlist.subnets().values()
            ),
            key=lambda net : net[0],
        ),
    )


@pytest.fixture
def doc(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[HdlSchematicDiagramDoc]:
    doc = HdlSchematicDiagramDoc("top")
    yield doc
    releaseUndoStacks(doc)
    assert qt_exceptions == []


def _port(
    scene     : DiagramScene,
    x         : float,
    y         : float,
    name      : str       = "clk",
    direction : Direction = Direction.IN
) -> PortItem:
    port = PortItem()
    port.setName(name)
    port.setDirection(direction)
    port.setPos(x, y)
    scene.addItems([port], undoable=True)
    return port


def test_undo_of_a_wire_over_a_wire(doc : HdlSchematicDiagramDoc) -> None:
    """The port was disconnected (review December #38)."""
    scene = doc._object
    port  = _port(scene, 0, 0)
    scene.addSegment(port.node(), QPointF(200, 0), undoable=True)
    before = _state(scene)
    scene.addSegment(QPointF(50, 0), QPointF(100, 0), undoable=True)
    assert _state(scene) == before, "it was already there"
    scene.undo_stack.undo()
    assert _state(scene) == before
    assert port.node().degree() == 1


def test_a_deleted_junction_pin_leaves_its_wires_joined(doc : HdlSchematicDiagramDoc) -> None:
    """Each wire became a net of its own (review December #41)."""
    scene = doc._object
    port  = _port(scene, 100, 0)
    for end in (QPointF(0, 0), QPointF(200, 0), QPointF(100, 100)):
        scene.addSegment(port.node(), end, undoable=True)
    before = _state(scene)
    scene.editDelete([port], undoable=True)
    wires, ((points, name, _suffix),) = _state(scene)
    assert wires == before[0]
    assert points == before[1][0][0], "still joined"
    assert name is None, "the port took its name with it"
    scene.undo_stack.undo()
    assert _state(scene) == before
    assert port.node().degree() == 3


def test_a_pin_deleted_from_a_straight_wire_leaves_one_wire(doc : HdlSchematicDiagramDoc) -> None:
    scene = doc._object
    scene.addSegment(QPointF(0, 0), QPointF(200, 0), undoable=True)
    before = _state(scene)
    port   = _port(scene, 100, 0)
    assert port.node().degree() == 2
    scene.editDelete([port], undoable=True)
    assert _state(scene) == before


def test_a_wire_deleted_from_a_junction_leaves_one_straight_wire(
    doc : HdlSchematicDiagramDoc
) -> None:
    """It left a point part way along, until the file was reopened."""
    scene = doc._object
    scene.addSegment(QPointF(0, 0), QPointF(200, 0), undoable=True)
    straight = _state(scene)
    scene.addSegment(QPointF(100, 0), QPointF(100, 100), undoable=True)
    before = _state(scene)
    index  = scene.undo_stack.index()
    (stem,) = [w for w in scene.netlist.segments() if w.sceneLine().dx() == 0]
    scene.editDelete([stem], undoable=True)
    assert _state(scene) == straight
    assert scene.undo_stack.index() == index + 1, "one undo step"
    scene.undo_stack.undo()
    assert _state(scene) == before
    scene.undo_stack.redo()
    assert _state(scene) == straight


EDITS = ["wire"] * 4 + ["port", "move", "rotate", "unwire", "delete", "rename"]
NAMES = ["", "a", "b", "b[7:0]", "b[15:8]", "c[3]"]
DIRS  = [Direction.IN, Direction.BI, Direction.OUT]


def _edit(scene : DiagramScene, rng : random.Random) -> str:
    """One random edit on a small grid, so that things often land on others."""
    def point() -> QPointF:
        return QPointF(10 * rng.randrange(6), 10 * rng.randrange(6))
    ports = sorted(
        (item for item in scene.items() if isinstance(item, PortItem)),
        key=lambda port : (_at(port.node()), id(port))
    )
    pos   = point()  # often on another port, which it then connects to
    links = scene.links([port.node() for port in ports])
    wires = [wire for wire in scene.netlist.segments() if wire not in links]
    wires.sort(key=lambda w : (_at(w.node1()), _at(w.node2())))
    match rng.choice(EDITS):
        case "port":
            name, direction = rng.choice(NAMES), rng.choice(DIRS)
            _port(scene, pos.x(), pos.y(), name, direction)
            return f"port {name} {direction} at {pos}"
        case "rename" if ports:
            port = rng.choice(ports)
            name, direction = rng.choice(NAMES), rng.choice(DIRS)
            scene.undo_stack.push(CmdEditPortPin(scene, port, name, direction))
            return f"rename {port.scenePos()} to {name} {direction}"
        case "move" if ports:
            port = rng.choice(ports)
            text = f"move {port.scenePos()} to {pos}"
            scene.editMove([port], pos - port.node().scenePos(), undoable=True)
            return text
        case "rotate" if ports:
            port = rng.choice(ports)
            scene.editRotateCW([port], undoable=True)
            return f"rotate {port.scenePos()}"
        case "unwire" if wires:
            wire = rng.choice(wires)
            text = f"remove {wire.sceneLine()}"
            scene.editDelete([wire], undoable=True)
            return text
        case "delete" if ports:
            port = rng.choice(ports)
            scene.editDelete([port], undoable=True)
            return f"delete {port.scenePos()}"
    start, end = point(), point()
    if rng.random() < 0.5:
        end.setX(start.x())
    else:
        end.setY(start.y())
    if start == end:
        end += QPointF(10, 0)
    scene.addSegment(start, end, undoable=True)
    return f"wire {start} to {end}"


@pytest.mark.parametrize("seed", range(40))
def test_random_edits_undo_and_redo(
    doc  : HdlSchematicDiagramDoc,
    seed : int,
) -> None:
    scene  = doc._object
    rng    = random.Random(seed)
    states = [_state(scene)]
    log    : list[str] = []
    for _ in range(20):
        log.append(_edit(scene, rng))
        states.append(_state(scene))
        scene.undo_stack.undo()
        assert _state(scene) == states[-2], f"undo: {log}"
        scene.undo_stack.redo()
        assert _state(scene) == states[-1], f"redo: {log}"
    assert scene.undo_stack.index() == len(log), "each is one undo step"
    for state in reversed(states[:-1]):
        scene.undo_stack.undo()
        assert _state(scene) == state, f"undo all: {log}"
    for state in states[1:]:
        scene.undo_stack.redo()
        assert _state(scene) == state, f"redo all: {log}"


@pytest.mark.parametrize("seed", range(20))
def test_random_edits_are_the_same_when_reopened(
    doc      : HdlSchematicDiagramDoc,
    seed     : int,
    tmp_path : Path,
) -> None:
    scene = doc._object
    rng   = random.Random(seed)
    path  = str(tmp_path / "top.sch.hdl.ce")
    log   : list[str] = []
    for _ in range(20):
        log.append(_edit(scene, rng))
        assert doc.save(path)
        loaded = HdlSchematicDiagramDoc.load(path)
        assert loaded is not None
        assert _state(loaded._object) == _state(scene), str(log)
