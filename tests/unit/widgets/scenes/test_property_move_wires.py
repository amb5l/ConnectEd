"""Moving a wired item by its properties leaves its wires (review §3 #24).

The Properties dialog applies its edits through ``scene.editProperties``.
"""

from __future__ import annotations

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QPointF

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.properties import PropertyAndLabelsEdit, PropertyChange

from ConnectEd.widgets.graphics.items.port     import PortItem
from ConnectEd.widgets.graphics.items.segment  import SegmentItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene


@pytest.fixture
def scene(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[DiagramScene]:
    """Ports a (100,100) and b (300,100) joined by a straight wire."""
    scene = DiagramScene(fresh=False)
    for name, x in (("a", 100), ("b", 300)):
        port = PortItem()
        port.setName(name)
        scene.addItem(port)
        port.setPos(x, 100)
    scene.addSegment(_port(scene, "a").node(), _port(scene, "b").node(), undoable=True)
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


def _wire(scene : DiagramScene) -> tuple[QPointF, QPointF]:
    (segment,) = [item for item in scene.items() if isinstance(item, SegmentItem)]
    line = segment.sceneLine()
    return (line.p1(), line.p2())


def _edit(port : PortItem, **values : object) -> list[PropertyAndLabelsEdit]:
    return [
        PropertyAndLabelsEdit(
            owner    = port,
            property = port.properties[name],
            edit     = PropertyChange(value=value),
            labels   = [],
        )
        for name, value in values.items()
    ]


def test_moving_a_wired_port_leaves_its_wire(scene : DiagramScene) -> None:
    a, b   = _port(scene, "a"), _port(scene, "b")
    wire   = _wire(scene)
    undos  = scene.undo_stack.count()

    scene.editProperties(_edit(a, X=100.0, Y=200.0), undoable=True)
    assert a.pos() == QPointF(100, 200)
    assert _wire(scene) == wire, "the wire stays where it was drawn"
    assert not a.node().segments(), "and is detached from the port that moved"
    assert len(b.node().segments()) == 1
    assert scene.undo_stack.count() == undos + 1, "one undo step"

    scene.undo()
    assert a.pos() == QPointF(100, 100)
    assert _wire(scene) == wire
    assert len(a.node().segments()) == 1, "undo reconnects it"


def test_a_port_turned_about_its_own_pin_keeps_its_wire(scene : DiagramScene) -> None:
    a    = _port(scene, "a")
    wire = _wire(scene)
    scene.editProperties(_edit(a, Rotation=90.0), undoable=True)
    assert a.rotation() == 90.0
    assert _wire(scene) == wire
    assert len(a.node().segments()) == 1


def test_an_edit_that_moves_nothing_leaves_the_wire_attached(scene : DiagramScene) -> None:
    a = _port(scene, "a")
    scene.editProperties(_edit(a, Name="clk"), undoable=True)
    assert a.name() == "clk"
    assert len(a.node().segments()) == 1


def test_it_works_without_undo(scene : DiagramScene) -> None:
    a    = _port(scene, "a")
    wire = _wire(scene)
    scene.editProperty(a, a.properties["X"], value=140.0, undoable=False)
    assert a.pos() == QPointF(140, 100)
    assert _wire(scene) == wire
    assert not a.node().segments()
