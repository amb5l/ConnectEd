"""Cut and Delete keep the netlist in step with the diagram (review §3 #7)."""

import pytest

from collections.abc import Callable, Iterator

from PyQt6.QtCore import QPointF

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.node     import NodeItem, FreeNodeItem
from ConnectEd.widgets.graphics.items.port     import PortItem
from ConnectEd.widgets.graphics.items.segment  import SegmentItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene

Remove = Callable[[DiagramScene], None]

REMOVERS : dict[str, Remove] = {
    "delete" : lambda scene: scene.editDelete(undoable=True),
    "cut"    : lambda scene: scene.editCut(QPointF(0, 0), undoable=True),
}


@pytest.fixture
def scene(connect_ed_app : ConnectEdApp) -> Iterator[DiagramScene]:
    """A port wired to an L-shaped wire: port -- (100,0) -- (100,100)."""
    scene = DiagramScene(fresh=False)
    port = PortItem()
    port.setName("a")
    scene.addItem(port)
    port.setPos(0, 0)
    scene.addSegment(port.node(), QPointF(100, 0), undoable=True)
    scene.addSegment(QPointF(100, 0), QPointF(100, 100), undoable=True)
    scene.clearSelection()
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()


def _port(scene : DiagramScene) -> PortItem:
    return next(item for item in scene.items() if isinstance(item, PortItem))


def _segmentAt(scene : DiagramScene, x : float, y : float) -> SegmentItem:
    return next(
        item for item in scene.items(QPointF(x, y))
        if isinstance(item, SegmentItem)
    )


def _state(scene : DiagramScene) -> tuple[int, int, int, int]:
    return (
        sum(isinstance(item, SegmentItem) for item in scene.items()),
        sum(isinstance(item, NodeItem) for item in scene.items()),
        len(scene.netlist.segments()),
        len(scene.netlist.nodes()),
    )


def _assertNetlistMatchesScene(scene : DiagramScene) -> None:
    """Everything in the netlist is in the diagram, and every wire is in the netlist."""
    netlist = scene.netlist
    assert all(seg.scene() is scene for seg in netlist.segments()), \
        "the netlist holds a segment that is not in the diagram"
    assert all(node.scene() is scene for node in netlist.nodes()), \
        "the netlist holds a node that is not in the diagram"
    drawn = {item for item in scene.items() if isinstance(item, SegmentItem)}
    assert drawn == set(netlist.segments())


@pytest.mark.parametrize("remove", REMOVERS.values(), ids=REMOVERS.keys())
def test_removing_a_wire(scene : DiagramScene, remove : Remove) -> None:
    before = _state(scene)
    _segmentAt(scene, 100, 50).setSelected(True)
    index = scene.undo_stack.index()

    remove(scene)
    _assertNetlistMatchesScene(scene)
    assert len(scene.netlist.segments()) == 1, "the other wire stays"
    assert scene.undo_stack.index() == index + 1, "one undo step"

    scene.undo_stack.undo()
    assert _state(scene) == before
    _assertNetlistMatchesScene(scene)


@pytest.mark.parametrize("remove", REMOVERS.values(), ids=REMOVERS.keys())
def test_removing_a_wired_port_leaves_its_wire_on_a_free_node(
    scene : DiagramScene, remove : Remove
) -> None:
    before = _state(scene)
    port = _port(scene)
    wire = _segmentAt(scene, 50, 0)
    port.setSelected(True)
    index = scene.undo_stack.index()

    remove(scene)
    assert port.scene() is None
    _assertNetlistMatchesScene(scene)
    assert len(scene.netlist.segments()) == 2, "both wires stay"
    ends = [wire.node1(), wire.node2()]
    assert all(isinstance(node, FreeNodeItem) for node in ends), \
        "the wire must end on a free node where the pin was"
    assert scene.undo_stack.index() == index + 1, "one undo step"

    scene.undo_stack.undo()
    assert _state(scene) == before
    assert port.node() in (wire.node1(), wire.node2()), "undo reattaches the wire"
    _assertNetlistMatchesScene(scene)


@pytest.mark.parametrize("remove", REMOVERS.values(), ids=REMOVERS.keys())
def test_removing_everything(scene : DiagramScene, remove : Remove) -> None:
    before = _state(scene)
    for item in scene.items():
        if isinstance(item, SegmentItem | PortItem):
            item.setSelected(True)
    index = scene.undo_stack.index()

    remove(scene)
    assert _state(scene) == (0, 0, 0, 0)
    assert scene.undo_stack.index() == index + 1, "one undo step"

    scene.undo_stack.undo()
    assert _state(scene) == before
    _assertNetlistMatchesScene(scene)


def _addJunction(scene : DiagramScene) -> FreeNodeItem:
    """A third wire at the corner, and the dot that joins the three."""
    scene.addSegment(QPointF(100, 0), QPointF(200, 0), undoable=True)
    scene.clearSelection()
    (dot,) = [
        node for node in scene.netlist.nodes()
        if isinstance(node, FreeNodeItem) and node.degree() == 3
    ]
    return dot


@pytest.mark.parametrize("remove", REMOVERS.values(), ids=REMOVERS.keys())
def test_a_junction_dot_stays_while_its_wires_do(scene : DiagramScene, remove : Remove) -> None:
    """It left the diagram but not the netlist (review December #43)."""
    dot    = _addJunction(scene)
    before = _state(scene)
    index  = scene.undo_stack.index()
    dot.setSelected(True)
    remove(scene)
    assert _state(scene) == before
    _assertNetlistMatchesScene(scene)
    assert scene.undo_stack.index() == index, "nothing to undo"


@pytest.mark.parametrize("remove", REMOVERS.values(), ids=REMOVERS.keys())
def test_a_junction_dot_goes_with_its_wires(scene : DiagramScene, remove : Remove) -> None:
    dot    = _addJunction(scene)
    before = _state(scene)
    dot.setSelected(True)
    for wire in scene.netlist.segments():
        wire.setSelected(True)
    remove(scene)
    assert _state(scene)[::2] == (0, 0), "no wires"
    assert dot.scene() is None
    _assertNetlistMatchesScene(scene)
    scene.undo_stack.undo()
    assert _state(scene) == before
    _assertNetlistMatchesScene(scene)
