"""Trigger every action of a menu, one at a time, and collect what goes wrong.

Each action runs on a document that is as it was before the last one: its undo
stack is wound back, and if the action closed it, it is built again.

Everything runs twice. In the first pass dialogs are cancelled, and so is
whatever an action leaves in progress. In the second, dialogs are accepted as
they open, and what is in progress is finished by clicking on the diagram.
"""

from __future__ import annotations

from typing            import Any, Self
from typing_extensions import override
from types             import SimpleNamespace
from abc               import ABC, abstractmethod
from collections.abc   import Callable, Iterable, Iterator
from contextlib        import contextmanager

from PyQt6.QtCore    import QMimeData, QPoint, QPointF, \
                            QRectF, QSizeF, QTimer
from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QGraphicsItem, \
                            QMenu, QMessageBox
from PyQt6.QtGui     import QAction, QContextMenuEvent

from ConnectEd.app       import session
from ConnectEd.scripting import Window

from ConnectEd.core.doc        import Doc, DocSubjectProtocol
from ConnectEd.core.excepthook import takeUncaughtErrors
from ConnectEd.core.types      import Edge, EdgeLoc

from ConnectEd.widgets.menu import Menu

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
from ConnectEd.domains.hdl.schematic.library_doc import HdlSchematicLibraryDoc

from ConnectEd.widgets.graphics.items.block      import BlockItem
from ConnectEd.widgets.graphics.items.block_pin  import BlockPinItem
from ConnectEd.widgets.graphics.items.ellipse    import EllipseItem
from ConnectEd.widgets.graphics.items.gate       import AndGateItem
from ConnectEd.widgets.graphics.items.line       import LineItem
from ConnectEd.widgets.graphics.items.net_label  import NetLabelItem
from ConnectEd.widgets.graphics.items.polyline   import PolylineItem
from ConnectEd.widgets.graphics.items.port       import PortItem
from ConnectEd.widgets.graphics.items.rectangle  import RectangleItem
from ConnectEd.widgets.graphics.items.symbol     import SymbolDefinitionItem, \
                                                         SymbolInstanceItem
from ConnectEd.widgets.graphics.items.symbol_pin import SymbolPinItem
from ConnectEd.widgets.graphics.items.tap        import TapItem
from ConnectEd.widgets.graphics.items.text       import TextItem
from ConnectEd.widgets.graphics.scenes.diagram   import DiagramScene
from ConnectEd.widgets.graphics.views.diagram    import DiagramView

from ConnectEd.widgets.graphics.items.mixin.menu    import ItemMenuMixin
from ConnectEd.widgets.graphics.views.diagram.mouse import MouseModifier

from .validators.windows import _new, _settle

Leaves = list[tuple[str, QAction]]


_kept : list[QMenu] = []


def leaves(menu : QMenu, path : str = "") -> Leaves:
    """A menu's actions and those of its submenus, named by the way to them."""
    if path == "":
        _kept.clear()
    _kept.append(menu)  # its actions are deleted with it
    found : Leaves = []
    for action in menu.actions():
        if action.isSeparator():
            continue
        name = path + action.text().replace("&", "").replace("...", "")
        if (sub_menu := action.menu()) is not None:
            found += leaves(sub_menu, name + " > ")
        else:
            found.append((name, action))
    return found


@contextmanager
def privateClipboard(window : Window) -> Iterator[None]:
    """Stand in for the system clipboard, which is the user's."""
    clipboard = SimpleNamespace(data=QMimeData())

    def setMimeData(data : QMimeData) -> None:
        clipboard.data = data
        window.menuBar()._actions.onClipboardDataChanged()

    clipboard.setMimeData = setMimeData
    clipboard.mimeData    = lambda: clipboard.data
    clipboard.setText     = lambda _text: None
    system = QApplication.clipboard
    QApplication.clipboard = staticmethod(lambda: clipboard)  # type: ignore[method-assign, assignment]
    try:
        yield
    finally:
        QApplication.clipboard = system  # type: ignore[method-assign]


@contextmanager
def shownMenus() -> Iterator[Leaves]:
    """Collect what the context menus that are opened offer, instead of
    showing them."""
    offered : Leaves = []
    Menu.exec = lambda self, *_args: offered.extend(leaves(self))  # type: ignore[method-assign, assignment, misc]
    try:
        yield offered
    finally:
        del Menu.exec  # uncovers QMenu's; assigning that here would unbind it


class Sweep:
    """Runs actions, and keeps count of them and of what they raise."""

    def __init__(self, window : Window, accept : bool) -> None:
        self.window = window
        self.accept = accept
        self.count  = 0

        self.failures      : list[str]      = []
        self.unimplemented : set[str]       = set()
        self._tried        : dict[int, int] = {}

        self._closer = QTimer()
        self._closer.setInterval(5)
        self._closer.timeout.connect(self._endDialog)

    def _endDialog(self) -> None:
        """End the dialog that is open, if any, so that the action goes on."""
        dialog = QApplication.activeModalWidget()
        if dialog is None:
            return
        tries = self._tried[id(dialog)] = self._tried.get(id(dialog), 0) + 1
        # A file dialog with no file chosen, or a dialog that refuses what is
        # in it, stays open when it is accepted.
        if isinstance(dialog, QDialog) and self.accept and tries == 1 \
        and not isinstance(dialog, QFileDialog | QMessageBox):
            dialog.accept()
        elif isinstance(dialog, QDialog):
            dialog.reject()
        else:
            dialog.close()

    def run(
        self   : Self,
        name   : str,
        action : Callable[[], object],
        after  : Callable[[], object]
    ) -> None:
        """Run an action, and what is to follow it."""
        self.count += 1
        self._tried.clear()
        takeUncaughtErrors()
        self._closer.start()
        raised = list[BaseException]()
        try:
            for step in (action, QApplication.processEvents, after, _settle):
                try:
                    step()
                except Exception as e:
                    raised.append(e)
        finally:
            self._closer.stop()
        raised += takeUncaughtErrors()
        if raised and all(isinstance(e, NotImplementedError) for e in raised):
            self.unimplemented.add(name)
        else:
            self.failures += [f"{name}: {type(e).__name__}: {e}" for e in raised]

    def finish(self, view : DiagramView) -> None:
        """End whatever an action left in progress."""
        if self.accept:
            for x, y in ((330, 330), (370, 390), (410, 430), (450, 490)):
                if view.state is view.stateIdle:
                    return
                click(view, QPointF(x, y))
        if view.state is not view.stateIdle:
            view.editCancel()
        assert view.interaction is None


def click(view : DiagramView, spos : QPointF) -> None:
    view.state.mouseMove(QPoint(), spos, MouseModifier.NONE)
    view.state.mouseLeftClick(view.mapFromScene(spos), spos, MouseModifier.NONE)


class Subject(ABC):
    """An open document with a window to run actions in."""

    name : str
    doc  : Doc

    def __init__(self, window : Window) -> None:
        self.window = window
        self.build()

    @abstractmethod
    def build(self) -> None:
        """Make the document and open its window."""

    @abstractmethod
    def subject(self) -> DocSubjectProtocol:
        """What the window is on."""

    def subwindows(self) -> list:
        return self.window.mdiArea().docSubjectSubWindows(self.doc, self.subject())

    def view(self) -> DiagramView:
        view = self.subwindows()[0].widget()
        assert isinstance(view, DiagramView)
        return view

    def restore(self) -> None:
        """Put everything back as it was before the last action."""
        for doc in session().openDocs():
            if doc is not self.doc:
                assert self.window.navigator().docClose(doc)
        if self.doc not in session().openDocs() or not self.subwindows():
            if self.doc in session().openDocs():
                assert self.window.navigator().docClose(self.doc)
            _settle()
            self.build()
        for subwindow in self.window.mdiArea().subWindowList():
            if subwindow is not self.subwindows()[0]:
                subwindow.close()
        _settle()
        self.window.mdiArea().activateSubWindow(self.subwindows()[0])
        self.subwindows()[0].widget().setFocus()
        self.rewind()

    def rewind(self) -> None:  # noqa: B027  (nothing to do in a library)
        """Undo what the last action did in the window."""

    def close(self) -> None:
        self.restore()
        assert self.window.navigator().docClose(self.doc)
        _settle()


class _Drawn(Subject):
    """A subject whose window shows a diagram."""

    _start : int

    @abstractmethod
    def scene(self) -> DiagramScene: ...

    @override
    def rewind(self) -> None:
        view, scene = self.view(), self.scene()
        if view.state is not view.stateIdle:
            view.editCancel()
        scene.undo_stack.setIndex(self._start)
        scene.clearSelection()
        view._zoomAbs(1.0)
        view.centerOn(300, 300)

    def items(self) -> dict[str, QGraphicsItem]:
        """One of each kind of thing that has a context menu, by a name that
        still finds it, or one like it, when the document is built again."""
        found : dict[str, QGraphicsItem] = {}
        scene = self.scene()
        top   = [i for i in scene.inOrder(scene.items()) if i.parentItem() is None]

        def name(item : QGraphicsItem) -> str:
            parent = item.parentItem()
            own    = type(item).__name__.removesuffix("Item")
            return own if parent is None else f"{name(parent)}.{own}"

        def add(items : Iterable[QGraphicsItem]) -> None:
            for item in items:
                if isinstance(item, ItemMenuMixin):
                    found.setdefault(name(item), item)
                add(item.childItems())

        # An item has its grips only while it is selected.
        for item in top:
            scene.clearSelection()
            item.setSelected(True)
            add([item])
            for part in item.childItems():
                if part.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable:
                    scene.clearSelection()
                    part.setSelected(True)
                    add([part])
        scene.clearSelection()
        return found

    def contextMenu(self, item : QGraphicsItem | None) -> Leaves:
        """What a right-click offers: on an item, or on the empty diagram."""
        view     = self.view()
        viewport = view.viewport()
        assert viewport is not None
        spos = QPointF(300, 300) if item is None else item.sceneBoundingRect().center()
        vpos = view.mapFromScene(spos)
        # Items overlap, so say which one is under the pointer.
        view._itemsAt = lambda _pos: [] if item is None else [item]  # type: ignore[method-assign]
        try:
            with shownMenus() as offered:
                view.contextMenuEvent(QContextMenuEvent(
                    QContextMenuEvent.Reason.Mouse, vpos, viewport.mapToGlobal(vpos)
                ))
        finally:
            del view._itemsAt
        # Every menu ends with those of the empty diagram.
        return offered if item is None and view.state is view.stateIdle else [
            (name, action) for name, action in offered
            if not name.startswith("Grid ") and " Properties" not in name
        ]


def _shapes() -> list[QGraphicsItem]:
    text = TextItem()
    text.setText("text")
    text.setPos(520, 100)
    return [
        RectangleItem(QPointF(400, 100), QSizeF(60, 40)),
        EllipseItem(QPointF(400, 200), QSizeF(60, 40)),
        LineItem(QPointF(400, 300), QPointF(460, 340)),
        PolylineItem(QPointF(400, 400), [QPointF(460, 400), QPointF(460, 460)]),
        text,
    ]


def _symbol(name : str) -> SymbolDefinitionItem:
    symbol = SymbolDefinitionItem()
    symbol.setName(name)
    symbol.setRect(QRectF(0.0, 0.0, 80.0, 60.0))
    pin = SymbolPinItem(symbol)
    pin.setName("a")
    pin.setLoc(EdgeLoc(Edge.LEFT, 20.0))
    return symbol


class Diagram(_Drawn):
    """A saved schematic diagram with one of everything on it."""

    name = "diagram"

    def build(self) -> None:
        doc = _new(self.window, HdlSchematicDiagramDoc)
        assert isinstance(doc, HdlSchematicDiagramDoc)
        self.doc   = doc
        scene      = doc._object
        used = _symbol("and2")
        # one that is not placed can be deleted
        self.symbol = _symbol("spare")
        scene.addSymbols([used, self.symbol])
        placed = SymbolInstanceItem()
        placed.syncFromDefinition(used, inherent=True)
        placed.setPos(200, 400)
        block = BlockItem(QPointF(200, 100), QPointF(300, 200))
        gate  = AndGateItem()
        gate.setPos(250, 300)
        port  = PortItem()
        port.setName("clk")
        port.setPos(100, 150)
        tap   = TapItem(QPointF(100, 500))
        label = NetLabelItem(value="net", pos=QPointF(150, 150))
        scene.addItems([placed, block, gate, port, tap, *_shapes()], undoable=True)
        pin = BlockPinItem()
        pin.setName("clk")
        pin.setLoc(EdgeLoc(Edge.LEFT, 50.0))
        scene.addBlockPin(block, pin, undoable=True)
        scene.addSegment(port.node(), pin.node(), undoable=True)
        scene.addItems([label], undoable=True)
        scene.clearSelection()
        assert doc.save("every_action.sch.hdl.ce")
        self._start = scene.undo_stack.index()

    def subject(self) -> DocSubjectProtocol:
        return self.scene()

    def scene(self) -> DiagramScene:
        return self.doc._object


class Library(Subject):
    """A saved library with one symbol in it."""

    name = "library"

    def build(self) -> None:
        doc = _new(self.window, HdlSchematicLibraryDoc)
        assert isinstance(doc, HdlSchematicLibraryDoc)
        self.doc    = doc
        self.symbol = _symbol("and2")
        doc._object.addSymbols([self.symbol])
        assert doc.save("every_action.lib.hdl.ce")

    def subject(self) -> DocSubjectProtocol:
        return self.doc._object


class SymbolEditor(_Drawn):
    """The editor of a library's symbol, with one of each shape drawn in it."""

    name = "symbol editor"

    def build(self) -> None:
        library = Library(self.window)
        self.doc, self.symbol = library.doc, library.symbol
        assert self.doc.showWindow(self.symbol)
        self.scene().addItems(_shapes(), undoable=True)
        self._start = self.scene().undo_stack.index()

    def subject(self) -> DocSubjectProtocol:
        return self.symbol

    def scene(self) -> Any:
        return self.doc._scenes[self.symbol]
