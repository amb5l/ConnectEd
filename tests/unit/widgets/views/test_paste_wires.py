"""Pasted and duplicated wires join the netlist (review §3 #10)."""

# views.diagram and widgets.window import each other. Import the window
# package first, as main() does, or views.diagram fails to import.
import ConnectEd.widgets.window  # noqa: F401

import pytest

from collections.abc import Iterator

from PyQt6.QtCore    import QMimeData, QPointF
from PyQt6.QtWidgets import QApplication

from typeguard import suppress_type_checks

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.node     import NodeItem
from ConnectEd.widgets.graphics.items.port     import PortItem
from ConnectEd.widgets.graphics.items.segment  import SegmentItem, SegmentPreviewItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene

from ConnectEd.widgets.graphics.views.diagram.interaction.edit import \
    EditPasteInteraction, EditDuplicateInteraction

OFFSET = QPointF(0, 300)


class _FakeClipboard:
    """Stands in for the system clipboard, so tests leave the user's alone."""

    def __init__(self) -> None:
        self._data : QMimeData | None = None

    def setMimeData(self, data : QMimeData) -> None:
        self._data = data

    def mimeData(self) -> QMimeData | None:
        return self._data


class _FakeDiagramView:
    """Just enough of DiagramView for an interaction (see test_polyline_place)."""

    def __init__(self, scene : DiagramScene) -> None:
        self._scene = scene

    def scene(self) -> DiagramScene:
        return self._scene


@pytest.fixture
def scene(
    connect_ed_app : ConnectEdApp,
    monkeypatch    : pytest.MonkeyPatch,
) -> Iterator[DiagramScene]:
    """A port wired to an L-shaped wire: port -- (100,0) -- (100,100)."""
    clipboard = _FakeClipboard()
    monkeypatch.setattr(QApplication, "clipboard", staticmethod(lambda: clipboard))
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


def _select(scene : DiagramScene, *classes : type) -> None:
    scene.clearSelection()
    for item in scene.items():
        if isinstance(item, classes):
            item.setSelected(True)


def _count(scene : DiagramScene, cls : type) -> int:
    return sum(isinstance(item, cls) for item in scene.items())


def _state(scene : DiagramScene) -> tuple[int, int, int, int, int]:
    return (
        _count(scene, PortItem),
        _count(scene, SegmentItem),
        _count(scene, NodeItem),
        len(scene.netlist.segments()),
        len(scene.netlist.nodes()),
    )


def _assertNetlistMatchesScene(scene : DiagramScene) -> None:
    assert _count(scene, SegmentPreviewItem) == 0, "a preview line was left behind"
    drawn = {item for item in scene.items() if isinstance(item, SegmentItem)}
    assert drawn == set(scene.netlist.segments())
    assert all(seg.node1() is not None and seg.node2() is not None for seg in drawn)
    assert all(node.scene() is scene for node in scene.netlist.nodes())


def _paste(scene : DiagramScene, pos : QPointF) -> EditPasteInteraction:
    with suppress_type_checks():
        return EditPasteInteraction(_FakeDiagramView(scene), pos)  # type: ignore[arg-type]


def test_paste_port_and_wires(scene : DiagramScene) -> None:
    before = _state(scene)
    _select(scene, PortItem, SegmentItem)
    scene.editCopy(QPointF(0, 0))
    index = scene.undo_stack.index()

    interaction = _paste(scene, OFFSET)
    assert interaction.valid()
    assert _count(scene, SegmentPreviewItem) == 2, "wires preview while placing"
    assert interaction.commit(OFFSET)

    assert _state(scene) == (2, 4, 6, 4, 6)
    _assertNetlistMatchesScene(scene)
    pasted = next(
        item for item in scene.items()
        if isinstance(item, PortItem) and item.pos() == OFFSET
    )
    assert len(pasted.node().segments()) == 1, "the pasted wire joins the pasted port"
    assert scene.undo_stack.index() == index + 1, "one undo step"

    scene.undo_stack.undo()
    assert _state(scene) == before
    _assertNetlistMatchesScene(scene)


def test_paste_a_wire_alone(scene : DiagramScene) -> None:
    before = _state(scene)
    scene.clearSelection()
    next(
        item for item in scene.items(QPointF(100, 50)) if isinstance(item, SegmentItem)
    ).setSelected(True)
    scene.editCopy(QPointF(0, 0))

    assert _paste(scene, OFFSET).commit(OFFSET)
    assert _state(scene) == (1, 3, 5, 3, 5)
    _assertNetlistMatchesScene(scene)

    scene.undo_stack.undo()
    assert _state(scene) == before


def test_cancelled_paste_leaves_nothing(scene : DiagramScene) -> None:
    before = _state(scene)
    _select(scene, PortItem, SegmentItem)
    scene.editCopy(QPointF(0, 0))
    index = scene.undo_stack.index()

    _paste(scene, OFFSET).cancel()
    assert _state(scene) == before
    _assertNetlistMatchesScene(scene)
    assert scene.undo_stack.index() == index


def test_duplicate_port_and_wires(scene : DiagramScene) -> None:
    before = _state(scene)
    _select(scene, PortItem, SegmentItem)
    index = scene.undo_stack.index()

    with suppress_type_checks():
        interaction = EditDuplicateInteraction(
            _FakeDiagramView(scene), scene.selectedItems(), QPointF(0, 0)  # type: ignore[arg-type]
        )
    assert interaction.valid()
    assert interaction.commit(OFFSET)

    assert _state(scene) == (2, 4, 6, 4, 6)
    _assertNetlistMatchesScene(scene)
    assert scene.undo_stack.index() == index + 1, "one undo step"

    scene.undo_stack.undo()
    assert _state(scene) == before
    _assertNetlistMatchesScene(scene)
