"""Wires turn with the group they are selected in (review §3 #22)."""

from __future__ import annotations

import pytest

from collections.abc import Iterator

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QGraphicsItem

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.node      import FreeNodeItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.segment   import SegmentItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene

PIVOT = QPointF(200, 200)
AWAY  = QPointF(200, 500)  # a turn about this lands clear of every port
Line  = tuple[tuple[float, float], tuple[float, float]]


@pytest.fixture
def scene(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[DiagramScene]:
    """Ports a and b joined by an L-shaped wire, and an unwired port c.

    a (100,100) -- (300,100) -- (300,200) b
    """
    scene = DiagramScene(fresh=False)
    for name, pos in (("a", (100, 100)), ("b", (300, 200)), ("c", (100, 300))):
        port = PortItem()
        port.setName(name)
        scene.addItem(port)
        port.setPos(*pos)
    scene.addSegment(_port(scene, "a").node(), QPointF(300, 100), undoable=True)
    scene.addSegment(QPointF(300, 100), _port(scene, "b").node(), undoable=True)
    scene.clearSelection()
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()
    assert qt_exceptions == []


def _port(scene : DiagramScene, name : str) -> PortItem:
    return next(
        item for item in scene.items()
        if isinstance(item, PortItem) and item.name() == name
    )


def _segments(scene : DiagramScene) -> list[SegmentItem]:
    return [item for item in scene.items() if isinstance(item, SegmentItem)]


def _lines(scene : DiagramScene) -> set[Line]:
    """Each wire as a pair of end points, in a fixed order."""
    lines : set[Line] = set()
    for segment in _segments(scene):
        line = segment.sceneLine()
        ends = sorted([(line.x1(), line.y1()), (line.x2(), line.y2())])
        lines.add((ends[0], ends[1]))
    return lines


def _turned(
    point     : tuple[float, float],
    clockwise : bool    = True,
    pivot     : QPointF = PIVOT,
) -> tuple[float, float]:
    """A quarter turn about pivot on screen, where y runs downwards."""
    dx, dy = point[0] - pivot.x(), point[1] - pivot.y()
    if clockwise:
        return (pivot.x() - dy, pivot.y() + dx)
    return (pivot.x() + dy, pivot.y() - dx)


def _turnedLines(
    lines     : set[Line],
    clockwise : bool    = True,
    pivot     : QPointF = PIVOT,
) -> set[Line]:
    turned : set[Line] = set()
    for p1, p2 in lines:
        ends = sorted([_turned(p1, clockwise, pivot), _turned(p2, clockwise, pivot)])
        turned.add((ends[0], ends[1]))
    return turned


def _everything(scene : DiagramScene) -> list[QGraphicsItem]:
    scene.editSelectAll()
    return scene._selectedTopItems()


def _assertNetlistMatchesScene(scene : DiagramScene) -> None:
    assert set(scene.netlist.segments()) == set(_segments(scene))
    for segment in _segments(scene):
        assert segment.node1() is not None and segment.node2() is not None


def _connected(scene : DiagramScene, *names : str) -> bool:
    subnets = {scene.netlist.nodeSubnet(_port(scene, name).node()) for name in names}
    return None not in subnets and len(subnets) == 1


@pytest.mark.parametrize("clockwise", [True, False])
def test_whole_diagram_turns_with_its_wires(
    scene     : DiagramScene,
    clockwise : bool,
) -> None:
    lines = _lines(scene)
    assert len(lines) == 2 and _connected(scene, "a", "b")
    places = {name: (_port(scene, name).pos().x(), _port(scene, name).pos().y())
              for name in "abc"}
    items = _everything(scene)
    assert any(isinstance(item, SegmentItem) for item in items)
    if clockwise:
        scene.editRotateCW(items, PIVOT, undoable=True)
    else:
        scene.editRotateCCW(items, PIVOT, undoable=True)
    assert _lines(scene) == _turnedLines(lines, clockwise)
    for name, place in places.items():
        port = _port(scene, name)
        assert (port.pos().x(), port.pos().y()) == _turned(place, clockwise), name
        assert port.rotation() == (90.0 if clockwise else 270.0)
    assert _connected(scene, "a", "b"), "the wire still joins a to b"
    assert not _connected(scene, "a", "c")
    _assertNetlistMatchesScene(scene)


def test_one_undo_puts_everything_back(scene : DiagramScene) -> None:
    lines = _lines(scene)
    steps = scene.undo_stack.count()
    scene.editRotateCW(_everything(scene), PIVOT, undoable=True)
    assert scene.undo_stack.count() == steps + 1, "one undo step"
    scene.undo_stack.undo()
    assert _lines(scene) == lines
    assert [_port(scene, name).rotation() for name in "abc"] == [0.0, 0.0, 0.0]
    assert _connected(scene, "a", "b")
    _assertNetlistMatchesScene(scene)
    scene.undo_stack.redo()
    assert _lines(scene) == _turnedLines(lines)
    assert _connected(scene, "a", "b")
    _assertNetlistMatchesScene(scene)


def test_four_turns_come_back_to_the_start(scene : DiagramScene) -> None:
    lines = _lines(scene)
    scene.editSelectAll()
    for turn in range(4):
        items = scene._selectedTopItems()
        assert sum(isinstance(item, SegmentItem) for item in items) == 2, (
            f"the wires are still selected before turn {turn + 1}"
        )
        scene.editRotateCW(items, PIVOT, undoable=True)
    assert _lines(scene) == lines
    assert [_port(scene, name).rotation() for name in "abc"] == [0.0, 0.0, 0.0]
    assert _connected(scene, "a", "b")
    _assertNetlistMatchesScene(scene)


def test_wires_alone_turn_and_leave_their_ports(scene : DiagramScene) -> None:
    lines = _lines(scene)
    scene.editRotateCW(list(_segments(scene)), AWAY, undoable=True)
    assert _lines(scene) == _turnedLines(lines, pivot=AWAY)
    assert _port(scene, "a").pos() == QPointF(100, 100), "the port did not move"
    assert not _connected(scene, "a", "b"), "the wire left the ports behind"
    _assertNetlistMatchesScene(scene)
    scene.undo_stack.undo()
    assert _lines(scene) == lines and _connected(scene, "a", "b")


def test_unselected_wire_is_left_behind(scene : DiagramScene) -> None:
    """Turning the ports without their wire detaches it, as Move does."""
    lines = _lines(scene)
    ports = [_port(scene, name) for name in "ab"]
    scene.editRotateCW(list(ports), PIVOT, undoable=True)
    assert _lines(scene) == lines, "the wire stayed where it was"
    assert _port(scene, "a").node().segments() == []
    assert not _connected(scene, "a", "b")
    _assertNetlistMatchesScene(scene)
    scene.undo_stack.undo()
    assert _connected(scene, "a", "b")
    assert _port(scene, "a").pos() == QPointF(100, 100)


def test_free_nodes_in_the_selection_are_ignored(scene : DiagramScene) -> None:
    lines = _lines(scene)
    nodes = [item for item in scene.items() if isinstance(item, FreeNodeItem)]
    assert nodes, "the corner of the wire is a free node"
    scene.editRotateCW([*_segments(scene), *nodes], AWAY, undoable=True)
    assert _lines(scene) == _turnedLines(lines, pivot=AWAY)
    # a free node on its own has nothing to turn
    steps = scene.undo_stack.count()
    corner = [item for item in scene.items() if isinstance(item, FreeNodeItem)]
    scene.editRotateCW(list(corner), PIVOT, undoable=True)
    assert scene.undo_stack.count() == steps


def test_a_wire_cannot_turn_in_place(scene : DiagramScene) -> None:
    lines = _lines(scene)
    with pytest.raises(ValueError, match="about a point"):
        scene.editRotateCW(list(_segments(scene)), None, undoable=True)
    assert _lines(scene) == lines


def test_turned_wire_joins_what_it_lands_on(scene : DiagramScene) -> None:
    """About PIVOT the long wire lands across port b, and connects to it."""
    scene.editRotateCW(list(_segments(scene)), PIVOT, undoable=True)
    assert _port(scene, "b").node().segments() != []
    assert not _connected(scene, "a", "b"), "but port a was left behind"
    _assertNetlistMatchesScene(scene)


def test_net_label_turns_with_its_wire_and_still_names_it(scene : DiagramScene) -> None:
    label = NetLabelItem(name="Name", value="DATA", pos=QPointF(200, 100))
    scene.addItems([label], undoable=True)
    subnet = scene.netlist.nodeSubnet(_port(scene, "a").node())
    assert subnet is not None and subnet.name == "DATA"
    scene.editRotateCW(_everything(scene), PIVOT, undoable=True)
    assert (label.pos().x(), label.pos().y()) == _turned((200, 100))
    subnet = scene.netlist.nodeSubnet(_port(scene, "a").node())
    assert subnet is not None and subnet.name == "DATA", "the label still names the wire"
    scene.undo_stack.undo()
    subnet = scene.netlist.nodeSubnet(_port(scene, "a").node())
    assert subnet is not None and subnet.name == "DATA"
    assert label.pos() == QPointF(200, 100)
