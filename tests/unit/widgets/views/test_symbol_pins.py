"""Placing, moving and deleting the pins of a symbol in the symbol editor
(review December #53)."""

from __future__ import annotations

import pytest

from types           import SimpleNamespace
from collections.abc import Iterator
from pathlib         import Path

from PyQt6.QtCore import QPoint, QPointF, QRectF

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import Direction, Edge, EdgeLoc

from ConnectEd.domains.hdl.schematic.library_doc import HdlSchematicLibraryDoc

from ConnectEd.widgets.graphics.items.rectangle  import RectangleItem
from ConnectEd.widgets.graphics.items.symbol     import SymbolDefinitionItem, \
                                                         SymbolInstanceItem
from ConnectEd.widgets.graphics.items.symbol_pin import SymbolPinItem
from ConnectEd.widgets.graphics.scenes.diagram   import DiagramScene
from ConnectEd.widgets.graphics.scenes.symbol    import SymbolScene
from ConnectEd.widgets.graphics.views.diagram    import DiagramView
from ConnectEd.widgets.graphics.views.symbol     import SymbolView

from ConnectEd.widgets.graphics.views.diagram.mouse import MouseModifier
from ConnectEd.widgets.graphics.views.diagram.state import base, place


class _Dialog:
    """The pin dialog, with its fields filled in."""
    accept = True

    def __init__(self, *_args : object) -> None: pass
    def exec(self) -> bool: return self.accept
    def getName(self) -> str: return "clk"
    def getDirection(self) -> Direction: return Direction.OUT


class _Editor:
    """A library with one 80 x 60 symbol, open in the symbol editor."""

    def __init__(self) -> None:
        self.doc    = HdlSchematicLibraryDoc("parts")
        self.symbol = SymbolDefinitionItem()
        self.symbol.setName("reg")
        self.symbol.setRect(QRectF(0.0, 0.0, 80.0, 60.0))
        self.doc._object.addSymbols([self.symbol])
        self.scene = SymbolScene.forEditing(self.symbol)
        self.doc._scenes[self.symbol] = self.scene
        self.view  = SymbolView(self.scene)

    def addPin(self, name : str, edge : Edge, offset : float) -> SymbolPinItem:
        pin = SymbolPinItem()
        pin.setName(name)
        pin.setLoc(EdgeLoc(edge, offset))
        symbol = self.scene.symbol()
        assert symbol is not None
        return self.scene.addSymbolPin(symbol, pin)

    def names(self) -> list[str]:
        """The symbol's pins, in the order in which they are saved."""
        symbol = self.scene.symbol()
        assert symbol is not None
        return [i.name() for i in symbol.childItems() if isinstance(i, SymbolPinItem)]

    def drag(self, start : QPointF, end : QPointF) -> None:
        none = MouseModifier.NONE
        self.view._mouse_press_vpos = self.view.mapFromScene(start)
        self.view.state.mouseLeftDragBegin(QPoint(), start, none)
        self.view.state.mouseLeftDragCont(QPoint(), end, none)
        self.view.state.mouseLeftDragEnd(QPoint(), end, none)

    def pins(self) -> list[SymbolPinItem]:
        """All that are in the scene, whether or not they are on the symbol."""
        return [i for i in self.scene.items() if isinstance(i, SymbolPinItem)]

    def move(self, x : float, y : float) -> None:
        self.view.state.mouseMove(QPoint(), QPointF(x, y), MouseModifier.NONE)

    def click(self, x : float, y : float) -> None:
        self.view.state.mouseLeftClick(QPoint(), QPointF(x, y), MouseModifier.NONE)


@pytest.fixture
def editor(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    monkeypatch    : pytest.MonkeyPatch,
) -> Iterator[_Editor]:
    status = SimpleNamespace(status=SimpleNamespace(setText=lambda _text: None))
    monkeypatch.setattr(
        base, "window", lambda: SimpleNamespace(statusBar=lambda: status)
    )
    monkeypatch.setattr(place, "PortPinItemDialog", _Dialog)
    monkeypatch.setattr(_Dialog, "accept", True)
    editor = _Editor()
    yield editor
    editor.view.setScene(None)
    releaseUndoStacks(editor.doc)
    assert qt_exceptions == []


@pytest.mark.parametrize("at, edge, offset", (
    ((-30.0, 20.0), Edge.LEFT,   20.0),
    ((110.0, 40.0), Edge.RIGHT,  40.0),
    ((30.0, -30.0), Edge.TOP,    30.0),
    ((50.0,  90.0), Edge.BOTTOM, 50.0),
    ((-30.0, 22.0), Edge.LEFT,   20.0),  # snaps to the grid
))
def test_the_pin_goes_on_the_nearest_edge(
    editor : _Editor,
    at     : tuple[float, float],
    edge   : Edge,
    offset : float,
) -> None:
    editor.view.placeSymbolPin()
    editor.move(200.0, 30.0)
    [pin] = editor.pins()
    assert pin.loc().edge is Edge.RIGHT, "it follows the pointer"
    editor.click(*at)
    assert editor.pins() == [pin]
    assert pin.parentItem() is editor.scene.symbol()
    assert pin.loc() == EdgeLoc(edge, offset)
    assert (pin.name(), pin.direction()) == ("clk", Direction.OUT)
    assert editor.view.state is editor.view.stateIdle


def test_undo_and_redo(editor : _Editor) -> None:
    editor.view.placeSymbolPin()
    editor.click(-30.0, 20.0)
    [pin] = editor.pins()
    assert editor.scene.undo_stack.count() == 1
    editor.view.editUndo()
    assert editor.pins() == [], "not left loose in the scene"
    editor.view.editRedo()
    assert editor.pins() == [pin]
    assert pin.parentItem() is editor.scene.symbol()
    assert pin.loc() == EdgeLoc(Edge.LEFT, 20.0)


@pytest.mark.parametrize("how", ("dialog", "escape", "undo", "save"))
def test_cancel_leaves_no_pin(
    editor : _Editor, tmp_path : Path, monkeypatch : pytest.MonkeyPatch, how : str
) -> None:
    monkeypatch.setattr(_Dialog, "accept", how != "dialog")
    editor.view.placeSymbolPin()
    assert len(editor.pins()) == (0 if how == "dialog" else 1)
    if how == "escape":
        editor.view.editCancel()
    elif how == "undo":
        editor.view.editUndo()
    elif how == "save":
        path = tmp_path / "parts.lib.hdl.ce"
        assert editor.doc.save(str(path))
        assert "SymbolPin" not in path.read_text(encoding="utf-8")
    assert editor.pins() == []
    assert editor.view.interaction is None
    assert editor.view.state is editor.view.stateIdle
    assert editor.scene.undo_stack.count() == 0


def test_the_pin_is_saved_with_the_symbol(editor : _Editor, tmp_path : Path) -> None:
    editor.view.placeSymbolPin()
    editor.click(110.0, 40.0)
    assert editor.doc.isModified()
    path = str(tmp_path / "parts.lib.hdl.ce")
    assert editor.doc.save(path)
    loaded = HdlSchematicLibraryDoc.load(path)
    assert loaded is not None
    symbol = loaded._object.getSymbol("reg")
    assert symbol is not None
    [pin] = [i for i in symbol.childItems() if isinstance(i, SymbolPinItem)]
    assert (pin.name(), pin.direction()) == ("clk", Direction.OUT)
    assert pin.loc() == EdgeLoc(Edge.RIGHT, 40.0)


def test_nothing_happens_without_a_symbol(editor : _Editor) -> None:
    empty = SymbolScene()
    view  = DiagramView(empty)
    view.placeSymbolPin()
    assert view.interaction is None and view.state is view.stateIdle
    view.setScene(None)


def _middle(pin : SymbolPinItem) -> QPointF:
    """Half way along the pin, clear of the grips at its ends."""
    return (pin.scenePos() + pin.node().scenePos()) / 2


def test_drag_a_pin_round_the_outline(editor : _Editor) -> None:
    pin  = editor.addPin("clk", Edge.LEFT, 20.0)
    undo = editor.scene.undo_stack
    editor.drag(_middle(pin), QPointF(110.0, 41.0))
    assert pin.loc() == EdgeLoc(Edge.RIGHT, 40.0)
    assert editor.view.state is editor.view.stateIdle
    assert undo.count() == 1
    editor.view.editUndo()
    assert pin.loc() == EdgeLoc(Edge.LEFT, 20.0)
    editor.view.editRedo()
    assert pin.loc() == EdgeLoc(Edge.RIGHT, 40.0)


def test_drag_a_pin_by_its_grip(editor : _Editor) -> None:
    pin = editor.addPin("clk", Edge.LEFT, 20.0)
    pin.setSelected(True)
    editor.drag(pin.scenePos(), QPointF(30.0, -20.0))
    assert pin.loc() == EdgeLoc(Edge.TOP, 30.0)


@pytest.mark.parametrize("held", (0, 1))
@pytest.mark.parametrize("how", ("body", "grip", "menu"))
def test_selected_pins_move_together(editor : _Editor, how : str, held : int) -> None:
    pins = [editor.addPin(f"d{i}", Edge.LEFT, 10.0 * (i + 1)) for i in range(3)]
    for pin in pins[:2]:
        pin.setSelected(True)
    to = QPointF(-20.0, 30.0 + 10.0 * held)  # 20 down, whichever is held
    if how == "menu":
        editor.view.editMovePins(pins[held])
        editor.click(to.x(), to.y())
    else:
        pin = pins[held]
        editor.drag(_middle(pin) if how == "body" else pin.scenePos(), to)
    assert [pin.loc().offset for pin in pins] == [30.0, 40.0, 30.0]
    assert editor.scene.undo_stack.count() == 1
    # d0 is now on d2, but pins in a symbol are not connected to each other
    assert editor.scene.netlist.segments() == []


def test_escape_puts_a_pin_back(editor : _Editor) -> None:
    pin = editor.addPin("clk", Edge.LEFT, 20.0)
    editor.view.editMovePins(pin)
    editor.move(110.0, 40.0)
    assert pin.loc() == EdgeLoc(Edge.RIGHT, 40.0)
    editor.view.editCancel()
    assert pin.loc() == EdgeLoc(Edge.LEFT, 20.0)
    assert editor.scene.undo_stack.count() == 0


def test_a_grip_offers_move(editor : _Editor) -> None:
    pin = editor.addPin("clk", Edge.LEFT, 20.0)
    pin.setSelected(True)
    grips = [h._grip for h in pin._handles.values() if h._grip is not None]
    assert grips
    for grip in grips:
        [move] = grip.ctxMenuItems(editor.view, QPointF())
        assert move.text() == "Move"
    move.trigger()
    editor.click(110.0, 40.0)
    assert pin.loc() == EdgeLoc(Edge.RIGHT, 40.0)


def test_delete_the_selected_pins(editor : _Editor, tmp_path : Path) -> None:
    pins = [editor.addPin(name, Edge.LEFT, 10.0 * i) for i, name in enumerate("abcd")]
    for pin in pins[1:3]:
        pin.setSelected(True)
    editor.view.editDelete()
    assert editor.names() == ["a", "d"]
    assert len(editor.pins()) == 2, "not left loose in the scene"
    assert editor.scene.undo_stack.count() == 1
    path = str(tmp_path / "parts.lib.hdl.ce")
    assert editor.doc.save(path)
    loaded = HdlSchematicLibraryDoc.load(path)
    assert loaded is not None
    symbol = loaded._object.getSymbol("reg")
    assert symbol is not None
    saved = [i.name() for i in symbol.childItems() if isinstance(i, SymbolPinItem)]
    assert saved == ["a", "d"]
    editor.view.editUndo()
    assert editor.names() == ["a", "b", "c", "d"], "back in their old order"


@pytest.mark.parametrize("how", ("delete", "cut", "copy"))
@pytest.mark.parametrize("graphic", (True, False))
def test_the_outline_stays(
    editor : _Editor, monkeypatch : pytest.MonkeyPatch, how : str, graphic : bool
) -> None:
    """Review December #78."""
    copied : list[object] = []  # and not the clipboard, which is the user's
    monkeypatch.setattr(editor.scene, "copy", lambda items, _pos: copied.extend(items))
    pin       = editor.addPin("clk", Edge.LEFT, 20.0)
    symbol    = editor.scene.symbol()
    rectangle = RectangleItem(QPointF(10.0, 10.0), QPointF(30.0, 30.0))
    if graphic:
        editor.scene.addItem(rectangle)
    editor.view.editSelectAll()
    assert symbol is not None and symbol.isSelected()
    if how == "delete":
        editor.view.editDelete()
    elif how == "cut":
        editor.view.editCut()
    else:
        editor.view.editCopy()
    assert symbol.scene() is editor.scene
    assert editor.pins() == [pin] and pin.parentItem() is symbol
    removed = graphic and how != "copy"
    assert (rectangle.scene() is editor.scene) == (graphic and not removed)
    assert copied == ([rectangle] if graphic and how != "delete" else [])
    assert editor.scene.undo_stack.count() == (1 if removed else 0)


def test_the_pins_of_a_placed_symbol_stay(editor : _Editor) -> None:
    editor.addPin("clk", Edge.LEFT, 20.0)
    placed = SymbolInstanceItem()
    placed.syncFromDefinition(editor.scene.editedSymbol())
    scene = DiagramScene(doc=None, fresh=False)
    scene.addItem(placed)
    view  = DiagramView(scene)
    [pin] = [i for i in placed.childItems() if isinstance(i, SymbolPinItem)]
    pin.setSelected(True)
    assert view._siblingEdgePins([pin]) == []
    view.editDelete()
    assert pin.parentItem() is placed
    assert pin.loc() == EdgeLoc(Edge.LEFT, 20.0)
    view.setScene(None)
    scene.undo_stack.clear()
