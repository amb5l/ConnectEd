"""What the actions of the items' menus do (review December #80 to #85). That
every action runs is for tests/integration/test_every_action.py."""

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from typing          import Any
from types           import SimpleNamespace
from collections.abc import Callable, Iterator

from PyQt6.QtCore    import Qt, QPointF
from PyQt6.QtWidgets import QDialog, QGraphicsItem, QMenu
from PyQt6.QtGui     import QAction, QColor

from ConnectEd.app        import ConnectEdApp
from ConnectEd.core.types import AlignH, Direction, MenuAction, MenuSub, \
                                 RectHandleId, NO_CHANGE

from ConnectEd.widgets.menu import Menu

from ConnectEd.widgets.dialogs.appearance import AppearanceDialog

from ConnectEd.widgets.graphics.presentation import LineTheme, LineThemes

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.gate      import AndGateItem, BufGateItem
from ConnectEd.widgets.graphics.items.line      import LineItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.items.symbol    import SymbolDefinitionItem, \
                                                       SymbolInstanceItem
from ConnectEd.widgets.graphics.items.text      import TextItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene
from ConnectEd.widgets.graphics.scenes.symbol   import SymbolScene
from ConnectEd.widgets.graphics.views.diagram   import DiagramView
from ConnectEd.widgets.graphics.views.symbol    import SymbolView

from ConnectEd.widgets.graphics.views.diagram.state import base, edit

RED = QColor(Qt.GlobalColor.red)


@pytest.fixture
def make(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    monkeypatch    : pytest.MonkeyPatch
) -> Iterator[Callable[..., DiagramView]]:
    """Makes a view of a scene with these items in it."""
    status = SimpleNamespace(setText=lambda _text: None)
    window = SimpleNamespace(
        statusBar=lambda: SimpleNamespace(status=status, xy=status, zoom=status)
    )
    monkeypatch.setattr(base, "window", lambda: window)
    views : list[DiagramView] = []

    def _make(*items : QGraphicsItem, scene : DiagramScene | None = None) -> DiagramView:
        scene = scene or DiagramScene()
        scene.addItems(list(items), undoable=True)
        scene.clearSelection()
        view = SymbolView(scene) if isinstance(scene, SymbolScene) else DiagramView(scene)
        views.append(view)
        return view
    yield _make
    for view in views:
        scene = view.scene()
        assert isinstance(scene, DiagramScene)
        scene.endInteractions()
        view.setScene(None)
        scene.undo_stack.clear()
    assert qt_exceptions == []


def _actions(view : DiagramView, item : Any) -> dict[str, QAction]:
    """The item's own actions, those in submenus as "Origin > Top Left"."""
    found : dict[str, QAction] = {}
    for entry in item.ctxMenuItems(view, QPointF()):
        if isinstance(entry, QMenu):
            found |= {f"{entry.title()} > {a.text()}": a for a in entry.actions()}
        else:
            found[entry.text()] = entry
    return found


def _undo(view : DiagramView) -> None:
    scene = view.scene()
    assert isinstance(scene, DiagramScene)
    scene.undo_stack.undo()


def _accept(monkeypatch : pytest.MonkeyPatch, name : str, **answers : Any) -> None:
    """Have the dialog of this name give these answers, and be accepted."""
    cls = getattr(edit, name)
    monkeypatch.setattr(cls, "exec", lambda _self: QDialog.DialogCode.Accepted)
    for method, answer in answers.items():
        monkeypatch.setattr(cls, method, lambda _self, answer=answer: answer)


# --- symbols (#80) -----------------------------------------------------------


def test_symbol_properties(
    make : Callable[..., DiagramView], monkeypatch : pytest.MonkeyPatch
) -> None:
    outline = SymbolDefinitionItem()
    symbol  = SymbolInstanceItem()
    for item, view in (
        (outline, make(scene=SymbolScene(outline))), (symbol, make(symbol))
    ):
        asked : list[object] = []
        monkeypatch.setattr(view, "editItemProperties", asked.append)
        _actions(view, item)["Properties..."].trigger()
        assert asked == [item]


def test_add_pin_is_only_for_the_outline(
    make : Callable[..., DiagramView], monkeypatch : pytest.MonkeyPatch
) -> None:
    outline = SymbolDefinitionItem()
    view    = make(scene=SymbolScene(outline))
    asked : list[bool] = []
    monkeypatch.setattr(view, "placeSymbolPin", lambda: asked.append(True))
    _actions(view, outline)["Add Pin..."].trigger()
    assert asked == [True]
    symbol = SymbolInstanceItem()
    assert "Add Pin..." not in _actions(make(symbol), symbol)


# --- ports (#81) -------------------------------------------------------------


def test_port_edit(
    make : Callable[..., DiagramView], monkeypatch : pytest.MonkeyPatch
) -> None:
    port = PortItem()
    view = make(port)
    name = port.name()
    _accept(
        monkeypatch, "PortPinItemDialog",
        getName="data", getDirection=Direction.OUT
    )
    _actions(view, port)["Edit..."].trigger()
    assert (port.name(), port.direction()) == ("data", Direction.OUT)
    _undo(view)
    assert port.name() == name


@pytest.mark.parametrize("cls", [PortItem, AndGateItem, BufGateItem, BlockPinItem])
def test_no_appearance(make : Callable[..., DiagramView], cls : type) -> None:
    """These have no colors or lines of their own to change."""
    item = cls()
    view = make(item)
    assert not (item.hasLine() or item.hasFill() or item.hasText())
    assert "Appearance..." not in _actions(view, item)


def test_gate_menu(
    make : Callable[..., DiagramView], monkeypatch : pytest.MonkeyPatch
) -> None:
    """Rotate is in the part of the menu that every item shares."""
    gate = AndGateItem(2)
    view = make(gate)
    asked : list[object] = []
    monkeypatch.setattr(view, "editItemProperties", asked.append)
    actions = _actions(view, gate)
    assert list(actions) == ["Properties..."]
    actions["Properties..."].trigger()
    assert asked == [gate]


# --- text (#82) --------------------------------------------------------------


@pytest.mark.parametrize("origin", RectHandleId)
def test_text_origin(make : Callable[..., DiagramView], origin : RectHandleId) -> None:
    text = TextItem(text="words")
    view = make(text)
    text.setOrigin(before := next(o for o in RectHandleId if o != origin))
    _actions(view, text)[f"Origin > {origin.value}"].trigger()
    assert text.origin() == origin
    ticked = [
        name for name, action in _actions(view, text).items()
        if name.startswith("Origin") and action.isChecked()
    ]
    assert ticked == [f"Origin > {origin.value}"]
    _undo(view)
    assert text.origin() == before


def test_text_alignment_and_mirror(make : Callable[..., DiagramView]) -> None:
    text = TextItem(text="words")
    view = make(text)
    text.setAlignH(AlignH.LEFT)
    _actions(view, text)["Alignment > Right"].trigger()
    assert text.alignH() == AlignH.RIGHT
    _actions(view, text)["Mirror Horizontal"].trigger()
    _actions(view, text)["Mirror Vertical"].trigger()
    assert text.mirrorH() and text.mirrorV()
    for _ in range(3):
        _undo(view)
    assert not text.mirrorH() and not text.mirrorV()
    assert text.alignH() == AlignH.LEFT


def test_text_edit(
    make : Callable[..., DiagramView], monkeypatch : pytest.MonkeyPatch
) -> None:
    """The item whose menu it is, whatever is selected."""
    text, other = TextItem(text="words"), TextItem(text="others")
    view = make(text, other)
    other.setSelected(True)
    _accept(monkeypatch, "TextItemDialog", getText="two\nlines", getBlock=True)
    _actions(view, text)["Edit..."].trigger()
    assert (text.text(), text.block()) == ("two\nlines", True)
    assert other.text() == "others"
    _undo(view)
    assert (text.text(), text.block()) == ("words", False)


# --- appearance of several items (#83) ---------------------------------------


def _drawn() -> tuple[RectangleItem, LineItem, TextItem]:
    return (
        RectangleItem(QPointF(0, 0), QPointF(100, 100)),
        LineItem(QPointF(0, 200), QPointF(100, 200)),
        TextItem(text="words"),
    )


def test_appearance_shows_what_items_share(
    make : Callable[..., DiagramView], monkeypatch : pytest.MonkeyPatch
) -> None:
    rect, line, _text = _drawn()
    make(rect, line)
    theme = rect.lineTheme()
    other = LineTheme(color=RED, width=theme.width + 1, style=theme.style)
    monkeypatch.setattr(line, "lineTheme", lambda: other)
    dialog = AppearanceDialog([rect, line])
    layout = dialog._line_layout
    assert layout is not None
    assert layout._theme == LineThemes(NO_CHANGE, NO_CHANGE, theme.style)
    assert layout.color_combo.currentText() == "<default>"
    assert layout.width_combo.currentText() == "<default>"
    assert layout.style_combo.currentText() == "<default = Solid>"


def test_appearance_changes_only_what_was_chosen(
    make : Callable[..., DiagramView], monkeypatch : pytest.MonkeyPatch
) -> None:
    rect, line, text = items = _drawn()
    block = BlockItem(QPointF(0, 300), QPointF(100, 400))
    view = make(*items, block)
    rect.setLineWidth(3.0)
    line.setLineStyle(Qt.PenStyle.DashLine)

    def state() -> list[object]:
        return [
            (i.lineOverride(), i.fillOverride(), i.textOverride())
            for i in (*items, block)
        ]
    before = state()
    _accept(monkeypatch, "AppearanceDialog")
    view.editAppearance([*items, block])
    assert state() == before
    _accept(monkeypatch, "AppearanceDialog", getLineColorChoice=RED)
    view.editAppearance([*items, block])
    assert [i.lineColor() for i in (rect, line, block)] == [RED] * 3
    assert (rect.lineWidth(), line.lineWidth()) == (3.0, None)
    assert (rect.lineStyle(), line.lineStyle()) == (None, Qt.PenStyle.DashLine)
    _undo(view)
    assert state() == before


# --- rotating in the symbol editor (#84) -------------------------------------


def test_rotate_leaves_the_outline(make : Callable[..., DiagramView]) -> None:
    outline = SymbolDefinitionItem()
    scene   = SymbolScene(outline)
    line    = LineItem(QPointF(0, 0), QPointF(50, 0))
    view    = make(line, scene=scene)
    before  = scene.undo_stack.index()
    outline.setSelected(True)
    view.editRotateCW()
    assert scene.undo_stack.index() == before
    where = outline.sceneBoundingRect()
    line.setSelected(True)
    view.editRotateCW()
    assert line.rotation() == 90
    assert outline.sceneBoundingRect() == where
    scene.undo_stack.undo()
    assert line.rotation() == 0


# --- submenus (#85) ----------------------------------------------------------


def test_submenu_is_kept(connect_ed_app : ConnectEdApp) -> None:
    chosen : list[str] = []
    menu = Menu()
    menu.addEntries([MenuSub("New", [
        MenuAction("Symbol", lambda: chosen.append("Symbol"))
    ])])
    menu.getSubMenus()["New"].getActions()["Symbol"].trigger()
    assert chosen == ["Symbol"]
