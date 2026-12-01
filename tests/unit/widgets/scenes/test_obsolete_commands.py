"""Commands that give up in their constructor are skipped, not run."""

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QPointF

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.node     import FreeNodeItem
from ConnectEd.widgets.graphics.items.segment  import SegmentItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene

from ConnectEd.widgets.graphics.scenes.diagram.cmd import cmdExec

from ConnectEd.widgets.graphics.scenes.diagram.cmd.conn   import CmdRemoveSegment
from ConnectEd.widgets.graphics.scenes.diagram.cmd.rubber import \
    CmdMovePreviewRubberJog, CmdMovePreviewRubberTee


@pytest.fixture
def scene(connect_ed_app : ConnectEdApp) -> Iterator[DiagramScene]:
    scene = DiagramScene(fresh=False)
    yield scene
    scene.undo_stack.clear()


@pytest.mark.parametrize("undoable", [False, True])
def test_cmd_exec_skips_obsolete_command(scene : DiagramScene, undoable : bool) -> None:
    cmd = CmdRemoveSegment(scene, SegmentItem())  # a segment with no nodes
    assert cmd.isObsolete()
    cmdExec(scene, cmd, undoable)  # used to run redo() and fail
    assert scene.undo_stack.count() == 0


def test_rubber_commands_outside_a_scene_are_obsolete(connect_ed_app : ConnectEdApp) -> None:
    # Used to raise RuntimeError: setObsolete before QUndoCommand.__init__.
    node1 = FreeNodeItem(QPointF(0, 0))
    node2 = FreeNodeItem(QPointF(100, 0))
    segment = SegmentItem(node1, node2)  # not in a scene
    assert CmdMovePreviewRubberTee(segment, node2).isObsolete()
    assert CmdMovePreviewRubberJog(segment, node2).isObsolete()
