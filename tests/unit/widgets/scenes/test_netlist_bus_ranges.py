"""Bus ranges the netlist cannot evaluate must not break it (review §3 #8)."""

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QPointF

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.port     import PortItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene

from ConnectEd.widgets.graphics.scenes.diagram.netlist import Subnet


@pytest.fixture
def scene(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[DiagramScene]:
    scene = DiagramScene(fresh=False)
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()
    # Name resolution runs inside undo commands, where an error reaches Qt.
    assert qt_exceptions == []


def _wirePorts(scene : DiagramScene, *names : str) -> Subnet:
    """Ports with these names, all on one wire. Returns the wire's subnet."""
    ports : list[PortItem] = []
    for index, name in enumerate(names):
        port = PortItem()
        port.setName(name)
        scene.addItem(port)
        port.setPos(0, 100 * index)
        ports.append(port)
    for index, port in enumerate(ports):
        scene.addSegment(port.node(), QPointF(200, 100 * index), undoable=True)
        if index:
            scene.addSegment(
                QPointF(200, 100 * (index - 1)), QPointF(200, 100 * index),
                undoable=True,
            )
    subnet = scene.netlist.nodeSubnet(ports[0].node())
    assert subnet is not None
    assert len(scene.netlist.subnets()) == 1, "the ports share one wire"
    return subnet


def test_parameterised_range_names_the_net(scene : DiagramScene) -> None:
    subnet = _wirePorts(scene, "data[WIDTH-1:0]")
    assert (subnet.name, subnet.suffix) == ("data", "WIDTH-1:0")
    # undo and redo run the same resolution
    scene.undo_stack.undo()
    scene.undo_stack.redo()
    assert len(scene.netlist.segments()) == 1


def test_identical_parameterised_ranges_agree(scene : DiagramScene) -> None:
    subnet = _wirePorts(scene, "data[WIDTH-1:0]", "data[WIDTH-1 : 0]")
    assert (subnet.name, subnet.suffix) == ("data", "WIDTH-1:0")


def test_different_parameterised_ranges_do_not_agree(scene : DiagramScene) -> None:
    subnet = _wirePorts(scene, "data[WIDTH-1:0]", "data[DEPTH-1:0]")
    assert subnet.name == "data"
    assert subnet.suffix is None, "widths that cannot be compared are unresolved"


def test_numeric_ranges_still_compare_by_width(scene : DiagramScene) -> None:
    subnet = _wirePorts(scene, "data[7:0]", "data[15:8]")
    assert subnet.name == "data"
    # either range may name the net: they are the same width and direction
    assert subnet.suffix in ("7:0", "15:8")


def test_numeric_ranges_of_different_width_do_not_agree(scene : DiagramScene) -> None:
    subnet = _wirePorts(scene, "data[7:0]", "data[3:0]")
    assert subnet.suffix is None


@pytest.mark.parametrize("name", ["data[1:2:3]", "data[:]", "data[7:)]", "data[7:0"])
def test_malformed_range_does_not_raise(scene : DiagramScene, name : str) -> None:
    subnet = _wirePorts(scene, name)
    assert subnet.name == "data"
    assert len(scene.netlist.segments()) == 1
