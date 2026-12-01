"""addSegment is one undo step, including endpoint nodes and segment splits."""

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QPointF

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.session import releaseUndoStacks

from ConnectEd.widgets.graphics.items.node     import NodeItem
from ConnectEd.widgets.graphics.items.segment  import SegmentItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene


@pytest.fixture
def scene(connect_ed_app : ConnectEdApp) -> Iterator[DiagramScene]:
    scene = DiagramScene(fresh=False)
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()


def _shape(scene : DiagramScene) -> tuple[list[tuple[float, ...]], int]:
    segments = sorted(
        (line.x1(), line.y1(), line.x2(), line.y2())
        for line in (seg.sceneLine() for seg in scene.items() if isinstance(seg, SegmentItem))
    )
    nodes = sum(isinstance(item, NodeItem) for item in scene.items())
    return segments, nodes


def test_wire_onto_wire_middle_is_one_undo_step(scene : DiagramScene) -> None:
    scene.addSegment(QPointF(0, 0), QPointF(100, 0), undoable=True)
    assert scene.undo_stack.count() == 1
    before = _shape(scene)

    # Ends on the middle of the first wire: splits it there.
    scene.addSegment(QPointF(50, 50), QPointF(50, 0), undoable=True)
    assert scene.undo_stack.count() == 2, "the click must be a single undo step"
    assert _shape(scene) != before

    scene.undo_stack.undo()
    assert _shape(scene) == before, "one undo must restore the diagram exactly"


def test_session_close_releases_undo_stacks(connect_ed_app : ConnectEdApp) -> None:
    from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
    session = connect_ed_app.session()
    doc_type = next(t for t in session.docTypes() if t.cls is HdlSchematicDiagramDoc)
    doc = session.new(doc_type)
    doc._object.addSegment(QPointF(0, 0), QPointF(100, 0), undoable=True)
    assert doc._object.undo_stack.count() == 1
    session.close(doc)
    assert doc._object.undo_stack.count() == 0
    releaseUndoStacks(doc)  # idempotent
