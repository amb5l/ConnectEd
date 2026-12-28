"""Items keep their order: in the file, so that saving again changes nothing,
and in depth, when a delete is undone (review December #71) or items are copied
(#77)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import random
import pytest

from collections.abc import Iterator
from pathlib         import Path

from PyQt6.QtCore    import QByteArray, QMimeData, QPointF, QXmlStreamWriter
from PyQt6.QtWidgets import QApplication, QGraphicsItem

from typeguard import suppress_type_checks

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import Edge

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.node      import FreeNodeItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.items.tap       import TapItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene

from ConnectEd.widgets.graphics.views.diagram.interaction.edit import \
    EditPasteInteraction, EditDuplicateInteraction

EXAMPLE = Path(__file__).parents[4] / "examples" / "jarv" / "jarv_core.sch.hdl.ce"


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


def _xml(scene : DiagramScene) -> str:
    data = QByteArray()
    scene.toXml(QXmlStreamWriter(data))
    return bytes(data.data()).decode("utf-8")


def _resave(path : Path, to : Path) -> str:
    """Open a file, save it unchanged under another name, and return that."""
    doc = HdlSchematicDiagramDoc.load(str(path))
    assert doc is not None
    assert doc.loadReport() is None, "all that was written is read"
    try:
        assert doc.save(str(to))
    finally:
        releaseUndoStacks(doc)
    return to.read_text(encoding="utf-8")


def _add(scene : DiagramScene, item : QGraphicsItem, x : float, y : float) -> None:
    item.setPos(x, y)
    scene.addItems([item], undoable=True)


def _rectangles(scene : DiagramScene, count : int) -> list[RectangleItem]:
    """Rectangles on top of each other, the last in front."""
    items = [RectangleItem() for _ in range(count)]
    for item in items:
        item.setWidth(100.0)
        item.setHeight(100.0)
        _add(scene, item, 0, 0)
    return items


def _stack(scene : DiagramScene, items : list[RectangleItem]) -> list[int]:
    """The rectangles as they are drawn, by index, the back one first."""
    found = [item for item in scene.items(scene.sceneRect()) if item in items]
    return [items.index(item) for item in reversed(found)]


def _blockWithPins(scene : DiagramScene, x : float, y : float) -> list[BlockPinItem]:
    block = BlockItem()
    block.setReference("U")
    pins  = []
    for i in range(4):
        pin = BlockPinItem()
        pin.setName(f"p{i}")
        pin.setLocEdge(Edge.LEFT)
        pin.setLocOffset(10.0 + 10.0 * i)
        pin.setParentItem(block)
        pins.append(pin)
    _add(scene, block, x, y)
    return pins


# -- files -----------------------------------------------------------------

def test_saving_the_example_again_changes_nothing(
    connect_ed_app : ConnectEdApp, tmp_path : Path
) -> None:
    first  = _resave(EXAMPLE, tmp_path / "1.sch.hdl.ce")
    second = _resave(tmp_path / "1.sch.hdl.ce", tmp_path / "2.sch.hdl.ce")
    assert second == first


@pytest.mark.parametrize("seed", [*range(5), 117])  # 117: review December #75
def test_saving_an_edited_diagram_again_changes_nothing(
    doc : HdlSchematicDiagramDoc, tmp_path : Path, seed : int
) -> None:
    scene = doc._object
    rng   = random.Random(seed)

    def spot() -> tuple[float, float]:
        return rng.randrange(0, 6) * 100.0, rng.randrange(0, 6) * 100.0

    def edit() -> None:
        kind = rng.choice((
            "wire", "wire", "wire", "wire", "label", "port", "block", "tap",
            "rectangle", "delete", "delete", "move", "undo", "redo",
        ))
        x, y = spot()
        if kind == "wire":
            dx, dy = rng.choice(((100, 0), (0, 100), (300, 0), (0, -200)))
            scene.addSegment(QPointF(x, y), QPointF(x + dx, y + dy), undoable=True)
        elif kind == "label":
            label = NetLabelItem(name="Name", value=rng.choice("abc"))
            _add(scene, label, x + 50, y)
        elif kind == "port":
            port = PortItem()
            port.setName(rng.choice("xyz"))
            _add(scene, port, x, y)
        elif kind == "block":
            _blockWithPins(scene, x, y)
        elif kind == "tap":
            _add(scene, TapItem(), x, y)
        elif kind == "rectangle":
            _add(scene, RectangleItem(), x, y)
        elif kind == "undo":
            scene.undo()
        elif kind == "redo":
            scene.redo()
        elif items := [  # junction dots go with their wires
            item for item in scene.inOrder(scene._topItems(scene.items()))
            if not isinstance(item, FreeNodeItem) and item.isVisible()
        ]:
            some = rng.sample(items, min(len(items), 3))
            if kind == "delete":
                scene.editDelete(some, undoable=True)
            else:
                scene.editMove(some, QPointF(100, 0), undoable=True)

    scene.addSegment(QPointF(0, 0), QPointF(600, 0), undoable=False)
    for _ in range(60):
        edit()
    path = tmp_path / "1.sch.hdl.ce"
    assert doc.save(str(path))
    first = path.read_text(encoding="utf-8")
    assert _resave(path, tmp_path / "2.sch.hdl.ce") == first


# -- undo ------------------------------------------------------------------

@pytest.mark.parametrize("gone", ([0], [2], [4], [1, 3], [3, 1], [0, 1, 2, 3, 4]))
def test_undoing_a_delete_puts_items_back_at_their_depth(
    scene : DiagramScene, gone : list[int]
) -> None:
    items  = _rectangles(scene, 5)
    before = _xml(scene)
    assert _stack(scene, items) == [0, 1, 2, 3, 4]
    scene.editDelete([items[i] for i in gone], undoable=True)
    assert _stack(scene, items) == [i for i in range(5) if i not in gone]
    scene.undo()
    assert _stack(scene, items) == [0, 1, 2, 3, 4]
    assert _xml(scene) == before


def test_deletes_undone_one_by_one_restore_the_depth(scene : DiagramScene) -> None:
    items = _rectangles(scene, 5)
    for i in (3, 0, 4, 1):
        scene.editDelete(items[i], undoable=True)
    assert _stack(scene, items) == [2]
    for expected in ([1, 2], [1, 2, 4], [0, 1, 2, 4], [0, 1, 2, 3, 4]):
        scene.undo()
        assert _stack(scene, items) == expected


def test_depth_survives_saving(
    scene : DiagramScene, doc : HdlSchematicDiagramDoc, tmp_path : Path
) -> None:
    items = _rectangles(scene, 5)
    for i, item in enumerate(items):
        item.setWidth(100.0 + i)
    scene.editDelete(items[1], undoable=True)
    path = tmp_path / "1.sch.hdl.ce"
    assert doc.save(str(path))
    reopened = HdlSchematicDiagramDoc.load(str(path))
    assert reopened is not None
    try:
        scene2 = reopened._object
        found  = [
            item.width() for item in reversed(scene2.items(scene2.sceneRect()))
            if isinstance(item, RectangleItem)
        ]
        assert found == [100.0, 102.0, 103.0, 104.0]
    finally:
        releaseUndoStacks(reopened)


def test_undoing_the_delete_of_wires_restores_the_file(
    scene : DiagramScene
) -> None:
    for i in range(4):
        scene.addSegment(QPointF(0, i * 100), QPointF(100, i * 100), undoable=True)
    before = _xml(scene)
    scene.clearSelection()
    scene.editDelete(
        [seg for seg in scene.netlist.segments() if seg.scenePos().y() in (0, 200)],
        undoable=True,
    )
    assert _xml(scene) != before
    scene.undo()
    assert _xml(scene) == before


@pytest.mark.parametrize("gone", ([0], [1, 2], [3], [0, 1, 2, 3]))
def test_undoing_the_delete_of_block_pins_restores_the_file(
    scene : DiagramScene, gone : list[int]
) -> None:
    pins   = _blockWithPins(scene, 200, 200)
    before = _xml(scene)
    scene.editDelete([pins[i] for i in gone], undoable=True)
    assert _xml(scene) != before
    scene.undo()
    assert _xml(scene) == before
    scene.redo()
    scene.undo()
    assert _xml(scene) == before


# -- copies ----------------------------------------------------------------

def _widths(items : list[QGraphicsItem]) -> list[float]:
    return [item.width() for item in items if isinstance(item, RectangleItem)]


def _selectedStack(scene : DiagramScene) -> list[float]:
    """The widths of the selected rectangles, the back one first."""
    return _widths([
        item for item in reversed(scene.items(scene.sceneRect()))
        if item.isSelected()
    ])


@pytest.fixture
def view(scene : DiagramScene, monkeypatch : pytest.MonkeyPatch) -> _FakeDiagramView:
    """A view of 12 selected rectangles on top of each other, each wider than
    the one behind it. The clipboard is not the user's."""
    clipboard = _FakeClipboard()
    monkeypatch.setattr(QApplication, "clipboard", staticmethod(lambda: clipboard))
    for i, item in enumerate(_rectangles(scene, 12)):
        item.setWidth(100.0 + i)
    # so that the order is not just that in which the items were added
    scene.editDelete(
        [item for item in scene.items()
         if isinstance(item, RectangleItem) and item.width() in (102.0, 107.0)],
        undoable=True
    )
    scene.undo()
    scene.editSelectAll()
    return _FakeDiagramView(scene)


STACK = [100.0 + i for i in range(12)]


def test_duplicates_stack_like_the_originals(
    scene : DiagramScene, view : _FakeDiagramView
) -> None:
    originals = scene.selectedItems()
    with suppress_type_checks():
        interaction = EditDuplicateInteraction(view, originals, QPointF(0, 0))  # type: ignore[arg-type]
    assert interaction.commit(QPointF(0, 300))
    assert not any(item.isSelected() for item in originals)
    assert _selectedStack(scene) == STACK


def test_pasted_copies_stack_like_the_originals(
    scene : DiagramScene, view : _FakeDiagramView
) -> None:
    originals = scene.selectedItems()
    scene.editCopy(QPointF(0, 0))
    with suppress_type_checks():
        interaction = EditPasteInteraction(view, QPointF(0, 300))  # type: ignore[arg-type]
    assert interaction.commit(QPointF(0, 300))
    assert not any(item.isSelected() for item in originals)
    assert _selectedStack(scene) == STACK
