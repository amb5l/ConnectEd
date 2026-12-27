"""The context menu acts on the item clicked, and keeps items on the grid
(review December #49, #50)."""

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from types           import SimpleNamespace
from collections.abc import Iterator

from PyQt6.QtCore    import QMimeData, QPointF
from PyQt6.QtWidgets import QApplication, QGraphicsItem
from PyQt6.QtGui     import QContextMenuEvent

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import Edge, EdgeLoc

from ConnectEd.widgets.menu import Menu

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.views.diagram   import DiagramView

from ConnectEd.widgets.graphics.views.diagram.state import base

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
