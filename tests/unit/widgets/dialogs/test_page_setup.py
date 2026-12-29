"""File > Page Setup changes the size of the sheet."""

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from types           import SimpleNamespace
from collections.abc import Callable, Iterator

from PyQt6.QtCore    import QPointF, QSizeF
from PyQt6.QtWidgets import QWidget

from ConnectEd.app       import ConnectEdApp
from ConnectEd.core.defs import DEFS

from ConnectEd.widgets.dialogs.page_setup import PageSetupDialog
from ConnectEd.widgets.window.mdi_area    import MdiArea
from ConnectEd.widgets.window.menu_bar    import actions as actions_module

from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene
from ConnectEd.widgets.graphics.scenes.symbol   import SymbolScene
from ConnectEd.widgets.graphics.views.diagram   import DiagramView, DiagramSubWindow
from ConnectEd.widgets.graphics.views.symbol    import SymbolSubWindow, SymbolView

from ConnectEd.widgets.window.menu_bar.actions import Actions
from ConnectEd.widgets.window.menu_bar.slots   import Slots

from ConnectEd.widgets.graphics.views.diagram.state import base

A4 = "A4 (landscape)"
A3 = "A3 (landscape)"


def _dialog(
    name    : str                     = A4,
    size    : QSizeF                  = DEFS["sheets"][A4],
    outside : Callable[[QSizeF], int] = lambda _size: 0
) -> PageSetupDialog:
    return PageSetupDialog(name, size, outside)


def _chosen(dialog : PageSetupDialog) -> tuple[str, QSizeF]:
    return dialog.sheetName(), dialog.sheetSize()


def _sheet(scene : DiagramScene) -> tuple[str, float, float]:
    return scene.getSheetName(), scene.getSheetWidth(), scene.getSheetHeight()


@pytest.mark.parametrize("name", DEFS["sheets"])
def test_opens_on_the_sheet_as_it_is(connect_ed_app : ConnectEdApp, name : str) -> None:
    dialog = _dialog(name, DEFS["sheets"][name])
    assert dialog._standard_button.isChecked()
    assert _chosen(dialog) == (name, DEFS["sheets"][name])


def test_goes_by_the_size_if_the_name_is_wrong(connect_ed_app : ConnectEdApp) -> None:
    assert _chosen(_dialog(A4, DEFS["sheets"][A3])) == (A3, DEFS["sheets"][A3])
    dialog = _dialog(A4, QSizeF(500, 400))
    assert dialog._custom_button.isChecked()
    assert _chosen(dialog) == ("Custom", QSizeF(500, 400))


def test_the_buttons_decide_which_applies(connect_ed_app : ConnectEdApp) -> None:
    dialog = _dialog()
    combo, width, height = \
        dialog._standard_combo, dialog._width_box, dialog._height_box
    assert (combo.isEnabled(), width.isEnabled(), height.isEnabled()) \
        == (True, False, False)
    combo.setCurrentText(A3)
    assert (width.value(), height.value()) == (1654, 1169)
    dialog._custom_button.click()
    assert (combo.isEnabled(), width.isEnabled(), height.isEnabled()) \
        == (False, True, True)
    width.setValue(2000)
    assert _chosen(dialog) == ("Custom", QSizeF(2000, 1169))
    dialog._standard_button.click()
    assert _chosen(dialog) == (A3, DEFS["sheets"][A3])


def test_keeps_a_name_of_your_own_with_its_size(connect_ed_app : ConnectEdApp) -> None:
    dialog = _dialog("Poster", QSizeF(500, 400))
    assert dialog.sheetName() == "Poster"
    dialog._width_box.setValue(600)
    assert dialog.sheetName() == "Custom"


def test_says_how_many_items_do_not_fit(connect_ed_app : ConnectEdApp) -> None:
    dialog = _dialog(outside=lambda size: 2 if size.width() < 1000 else 0)
    assert dialog._warning_label.text() == ""
    dialog._standard_combo.setCurrentText("A4 (portrait)")
    assert dialog._warning_label.text() == "2 items will not fit on this sheet."


def test_items_outside(connect_ed_app : ConnectEdApp) -> None:
    scene = DiagramScene(fresh=False)
    scene.addItems([
        RectangleItem(QPointF(x, 100), QPointF(x + 100, 200)) for x in (100, 1100, 2000)
    ])
    assert scene.itemsOutside(DEFS["sheets"][A4]) == 2  # one of them partly
    assert scene.itemsOutside(DEFS["sheets"][A3]) == 1
    assert scene.itemsOutside(QSizeF(3000, 1000)) == 0


@pytest.fixture
def status_bar(
    connect_ed_app : ConnectEdApp, monkeypatch : pytest.MonkeyPatch
) -> None:
    """What a view writes to, in place of the main window's."""
    status = SimpleNamespace(setText=lambda _text: None)
    window = SimpleNamespace(
        statusBar=lambda: SimpleNamespace(status=status, xy=status, zoom=status)
    )
    monkeypatch.setattr(base, "window", lambda: window)


@pytest.fixture
def view(
    status_bar : None, qt_exceptions : list[BaseException]
) -> Iterator[DiagramView]:
    scene = DiagramScene()
    scene.editSheet(A4, DEFS["sheets"][A4])
    view = DiagramView(scene)
    yield view
    view.setScene(None)
    scene.undo_stack.clear()
    assert qt_exceptions == []


@pytest.mark.parametrize("accept", [True, False])
def test_page_setup(
    view : DiagramView, monkeypatch : pytest.MonkeyPatch, accept : bool
) -> None:
    scene = view.scene()
    assert isinstance(scene, DiagramScene)
    before = _sheet(scene)

    def choose(dialog : PageSetupDialog) -> bool:
        dialog._standard_combo.setCurrentText(A3)
        return accept
    monkeypatch.setattr(PageSetupDialog, "exec", choose)
    view.editPageSetup()
    assert view.state is view.stateIdle
    assert _sheet(scene) == ((A3, 1654, 1169) if accept else before)
    assert scene.undo_stack.count() == accept  # one step
    if accept:
        scene.undo_stack.undo()
        assert _sheet(scene) == before
        scene.undo_stack.redo()
        assert _sheet(scene) == (A3, 1654, 1169)


def test_no_change_is_no_step(
    view : DiagramView, monkeypatch : pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(PageSetupDialog, "exec", lambda _dialog: True)
    view.editPageSetup()
    scene = view.scene()
    assert isinstance(scene, DiagramScene)
    assert scene.undo_stack.count() == 0


def test_is_only_for_diagrams(
    status_bar : None, monkeypatch : pytest.MonkeyPatch
) -> None:
    window = QWidget()
    area   = MdiArea()
    monkeypatch.setattr(window, "mdiArea", lambda: area, raising=False)
    monkeypatch.setattr(actions_module, "window", lambda: window)
    slots   = Slots()  # a connection does not keep it
    actions = Actions(slots)
    assert not actions.filePageSetup.isEnabled()
    diagram = DiagramSubWindow()
    sheet   = DiagramScene()
    diagram.setWidget(DiagramView(sheet))
    actions.onSubWindowActivated(diagram)
    assert actions.filePageSetup.isEnabled()
    symbol = SymbolSubWindow()
    scene  = SymbolScene()
    symbol.setWidget(SymbolView(scene))
    actions.onSubWindowActivated(symbol)
    assert actions.viewZoomSheet.isEnabled()
    assert not actions.filePageSetup.isEnabled()
    actions.onSubWindowActivated(None)
