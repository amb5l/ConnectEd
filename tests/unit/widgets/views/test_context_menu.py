"""The context menu acts on the item clicked, and keeps items on the grid
(review December #49, #50). Duplicate places a copy (#52)."""

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from types           import SimpleNamespace
from collections.abc import Iterator

from PyQt6.QtCore    import QMimeData, QPointF
from PyQt6.QtWidgets import QApplication, QGraphicsItem
from PyQt6.QtGui     import QAction, QContextMenuEvent

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import Edge, EdgeLoc

from ConnectEd.widgets.menu import Menu

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.items.segment   import SegmentItem
from ConnectEd.widgets.graphics.items.symbol    import SymbolDefinitionItem
from ConnectEd.widgets.graphics.scenes.symbol   import SymbolScene
from ConnectEd.widgets.graphics.views.diagram   import DiagramView

from ConnectEd.widgets.window.menu_bar.actions import Actions

from ConnectEd.widgets.graphics.views.diagram.mouse import MouseModifier
from ConnectEd.widgets.graphics.views.diagram.state import base

from ConnectEd.widgets.graphics.views.diagram.interaction.edit import \
    EditDuplicateInteraction

IN_R1 = QPointF( 33, 27)  # off the grid, and clear of the grips
IN_R2 = QPointF(233, 27)


class _Diagram:
    """Three rectangles in a row, and a block with a pin."""

    def __init__(self, monkeypatch : pytest.MonkeyPatch) -> None:
        self.doc   = HdlSchematicDiagramDoc("top")
        self.scene = self.doc._object
        self.r1, self.r2, self.r3 = self.rects = [
            RectangleItem(QPointF(x, 0), QPointF(x + 100, 100))
            for x in (0, 200, 400)
        ]
        self.block = BlockItem(QPointF(0, 200), QPointF(100, 300))
        self.scene.addItems([*self.rects, self.block], undoable=True)
        self.pin = self.scene.addBlockPin(self.block, BlockPinItem(), undoable=True)
        self.pin.setLoc(EdgeLoc(Edge.LEFT, 50.0))
        self.scene.clearSelection()
        self.view = DiagramView(self.scene)
        self.view.resize(800, 600)
        self.view.grid.snap = True
        self.menus : list[Menu] = []
        monkeypatch.setattr(Menu, "exec", lambda menu, *_: self.menus.append(menu))

    def open(self, spos : QPointF) -> Menu:
        """Right-click at a point."""
        self.view._mouse_spos = spos
        vpos = self.view.mapFromScene(spos)
        self.view.contextMenuEvent(QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse, vpos, self.view.mapToGlobal(vpos)
        ))
        return self.menus.pop()

    def choose(self, spos : QPointF, text : str) -> None:
        """Right-click at a point and choose an action."""
        menu = self.open(spos)  # it owns its actions, so keep it
        action, = [a for a in menu.actions() if a.text() == text]
        action.trigger()

    def left(self) -> list[QGraphicsItem]:
        """The rectangles still in the diagram."""
        return [r for r in self.rects if r.scene() is self.scene]


@pytest.fixture
def d(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    monkeypatch    : pytest.MonkeyPatch
) -> Iterator[_Diagram]:
    status = SimpleNamespace(setText=lambda _text: None)
    window = SimpleNamespace(
        statusBar=lambda: SimpleNamespace(status=status, xy=status, zoom=status)
    )
    monkeypatch.setattr(base, "window", lambda: window)
    clipboard = SimpleNamespace(data=QMimeData())
    clipboard.mimeData    = lambda: clipboard.data
    clipboard.setMimeData = lambda data: setattr(clipboard, "data", data)
    monkeypatch.setattr(QApplication, "clipboard", staticmethod(lambda: clipboard))
    diagram = _Diagram(monkeypatch)
    yield diagram
    diagram.scene.endInteractions()
    diagram.view.setScene(None)
    releaseUndoStacks(diagram.doc)
    assert qt_exceptions == []


@pytest.mark.parametrize("action", ["Delete", "Cut"])
def test_acts_on_the_item_clicked(d : _Diagram, action : str) -> None:
    d.r1.setSelected(True)
    d.choose(IN_R2, action)
    assert d.left() == [d.r1, d.r3]


def test_copies_the_item_clicked(d : _Diagram) -> None:
    d.r1.setSelected(True)
    d.choose(IN_R2, "Copy")
    before = set(d.scene.items())
    d.scene.clearSelection()
    d.view.editPaste()
    d.view.state._commit(d.view._mouse_spos)  # where it was copied from
    pasted = [
        i for i in d.scene.items()
        if isinstance(i, RectangleItem) and i not in before
    ]
    assert [i.pos() for i in pasted] == [d.r2.pos()]


def test_right_click_selects_only_the_item_clicked(d : _Diagram) -> None:
    d.r1.setSelected(True)
    d.open(IN_R2)
    assert d.scene.selectedItems() == [d.r2]


@pytest.mark.parametrize("action, left", [("Delete", 1), ("Cut", 1), ("Copy", 3)])
def test_keeps_a_selection_clicked_on(d : _Diagram, action : str, left : int) -> None:
    d.r1.setSelected(True)
    d.r2.setSelected(True)
    d.choose(IN_R2, action)
    assert len(d.left()) == left
    assert d.r3 in d.left()


def test_right_click_on_nothing_keeps_the_selection(d : _Diagram) -> None:
    d.r1.setSelected(True)
    d.open(QPointF(150, 150))
    assert d.scene.selectedItems() == [d.r1]


def test_right_click_selects_a_block_pin_not_its_block(d : _Diagram) -> None:
    d.r1.setSelected(True)
    d.open(d.pin.sceneBoundingRect().center())
    # its node and arrow are selected with it
    assert d.pin.isSelected()
    assert set(d.scene.selectedItems()) <= {d.pin, *d.pin.childItems()}


@pytest.mark.parametrize("action", ["Slide", "Move"])
@pytest.mark.parametrize("start", [IN_R1, QPointF(4, 27)], ids=["inside", "near edge"])
def test_stays_on_the_grid(d : _Diagram, action : str, start : QPointF) -> None:
    before = d.r1.pos()
    d.choose(start, action)
    d.view.state._update(start + QPointF(100, 100))
    d.view.state._commit(start + QPointF(100, 100))
    assert d.r1.pos() - before == QPointF(100, 100)


@pytest.mark.parametrize("action", ["Slide", "Move"])
def test_moves_freely_with_snap_off(d : _Diagram, action : str) -> None:
    d.view.grid.snap = False
    before = d.r1.pos()
    d.choose(IN_R1, action)
    d.view.state._commit(IN_R1 + QPointF(13, 17))
    moved = d.r1.pos() - before - QPointF(13, 17)
    assert abs(moved.x()) <= 1 and abs(moved.y()) <= 1  # to the nearest pixel


@pytest.mark.parametrize("slide", [True, False])
def test_a_move_may_start_at_the_origin(d : _Diagram, slide : bool) -> None:
    before = d.r1.pos()
    (d.view.editSlide if slide else d.view.editMove)([d.r1], QPointF(0, 0))
    d.view.state._commit(QPointF(20, 30))
    assert d.r1.pos() - before == QPointF(20, 30)


def _click(d : _Diagram, spos : QPointF) -> None:
    vpos = d.view.mapFromScene(spos)
    d.view.state.mouseMove(vpos, spos, MouseModifier.NONE)
    d.view.state.mouseLeftClick(vpos, spos, MouseModifier.NONE)


def _copies(d : _Diagram) -> list[QPointF]:
    """Where the new rectangles are, relative to the first."""
    return [
        i.pos() - d.r1.pos() for i in d.scene.items()
        if isinstance(i, RectangleItem) and i not in d.rects
    ]


def test_menu_duplicates_the_item_clicked(d : _Diagram) -> None:
    d.r1.setSelected(True)
    before = d.scene.undo_stack.index()
    d.choose(IN_R2, "Duplicate")
    assert d.view.state is d.view.stateEditDuplicate
    _click(d, IN_R2 + QPointF(0, 300))
    # held by the point clicked, and on the grid
    assert _copies(d) == [QPointF(200, 300)]
    assert d.view.state is d.view.stateIdle
    assert d.scene.undo_stack.index() == before + 1
    d.scene.undo_stack.undo()
    assert _copies(d) == []


def test_key_duplicates_the_selection_at_the_mouse(d : _Diagram) -> None:
    d.r1.setSelected(True)
    d.r2.setSelected(True)
    d.view._mouse_spos = QPointF(153, 454)
    d.view.editDuplicate()
    # the centre of the two is at the mouse before it moves
    assert sorted(p.x() for p in _copies(d)) == [0, 200]
    assert {p.y() for p in _copies(d)} == {400}
    _click(d, QPointF(253, 454))
    assert sorted(p.x() for p in _copies(d)) == [100, 300]


def test_cancel_leaves_no_copy(d : _Diagram) -> None:
    d.r1.setSelected(True)
    d.view.editDuplicate()
    d.view.editCancel()
    assert _copies(d) == []
    assert d.view.state is d.view.stateIdle


def test_duplicate_during_an_interaction_cancels_it(d : _Diagram) -> None:
    d.r1.setSelected(True)
    d.view.editDuplicate()
    d.view.editDuplicate()
    assert _copies(d) == []
    assert d.view.state is d.view.stateIdle


def test_duplicate_with_nothing_selected(d : _Diagram) -> None:
    d.view.editDuplicate()
    assert d.view.state is d.view.stateIdle


def test_paste_with_nothing_to_paste(d : _Diagram) -> None:
    d.view.editPaste()
    assert d.view.state is d.view.stateIdle


def test_duplicate_a_labelled_wire(d : _Diagram) -> None:
    """Its label is selected with it, and is copied too."""
    d.scene.addSegment(QPointF(0, 400), QPointF(100, 400), undoable=True)
    wire, = [i for i in d.scene.items() if isinstance(i, SegmentItem)]
    label = NetLabelItem(name="Name", value="data", pos=QPointF(50, 400))
    d.scene.addItems([label], undoable=True)
    d.scene.clearSelection()
    wire.setSelected(True)
    assert label.isSelected()
    d.view.editDuplicate(pos=QPointF(0, 400))
    _click(d, QPointF(0, 500))
    lines = [i.sceneLine() for i in d.scene.items() if isinstance(i, SegmentItem)]
    assert sorted(line.y1() for line in lines) == [400, 500]
    labels = [i for i in d.scene.items() if isinstance(i, NetLabelItem)]
    assert {(i.name(), i.value()) for i in labels} == {("Name", "data")}
    assert sorted(i.pos().y() for i in labels) == [400, 500]


def test_ctrl_drag_from_a_label(d : _Diagram) -> None:
    """Nothing to duplicate, and nothing raised."""
    label = d.block.labelAdd(d.block.properties["Reference"])
    d.scene.clearSelection()
    label.setSelected(True)
    d.view.state.interact(
        EditDuplicateInteraction(d.view, d.scene.selectedItems(), QPointF(0, 0)),
        d.view.stateEditDuplicate
    )
    assert d.view.state is d.view.stateIdle


def test_edit_menu_duplicate_is_grey_with_nothing_to_duplicate(d : _Diagram) -> None:
    names   = ["Cut", "Copy", "Delete", "Duplicate", "Appearance"]
    actions = SimpleNamespace(_scene=d.scene, **{f"edit{n}": QAction() for n in names})
    def enabled(*items : QGraphicsItem) -> bool:
        d.scene.clearSelection()
        for item in items:
            item.setSelected(True)
        Actions.onSelectionChanged(actions)  # type: ignore[arg-type]
        return actions.editDuplicate.isEnabled()
    assert not enabled()
    assert enabled(d.r1)
    assert not enabled(d.pin)  # part of its block
    assert enabled(d.r1, d.pin)
    actions._scene = None
    assert not enabled(d.r1)


def test_symbol_outline_is_not_duplicated(connect_ed_app : ConnectEdApp) -> None:
    outline = SymbolDefinitionItem()
    scene = SymbolScene(outline)
    outline.setSelected(True)
    assert scene.selectedItems() != []
    assert not scene.canDuplicate()
    scene.undo_stack.clear()
