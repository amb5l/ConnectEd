"""A net name from a label must go when the labelled segment is removed."""

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QPointF

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.segment   import SegmentItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene


@pytest.fixture
def scene(connect_ed_app : ConnectEdApp) -> Iterator[DiagramScene]:
    scene = DiagramScene(fresh=False)
    yield scene
    scene.undo_stack.clear()


def _segmentAt(scene : DiagramScene, x : float, y : float) -> SegmentItem:
    return next(
        item for item in scene.items(QPointF(x, y))
        if isinstance(item, SegmentItem)
    )


def test_removing_labelled_segment_from_loop_drops_name(scene : DiagramScene) -> None:
    # A closed square: removing one side does not split the subnet.
    corners = [QPointF(0, 0), QPointF(100, 0), QPointF(100, 100), QPointF(0, 100)]
    for p1, p2 in zip(corners, corners[1:] + corners[:1], strict=True):
        scene.addSegment(p1, p2)

    label = NetLabelItem(name="Name", value="DATA", pos=QPointF(50, 0))  # on top side
    scene.addItem(label)
    scene.netlist.onNetLabelChanged(label)

    left = _segmentAt(scene, 0, 50).node1()
    assert left is not None
    subnet = scene.netlist.nodeSubnet(left)
    assert subnet is not None
    assert subnet.name == "DATA", "precondition: the label names the loop"

    scene.removeSegment(_segmentAt(scene, 50, 0))

    subnet = scene.netlist.nodeSubnet(left)
    assert subnet is not None, "the other three sides are still one subnet"
    assert subnet.name != "DATA", "nothing touches the label any more"
