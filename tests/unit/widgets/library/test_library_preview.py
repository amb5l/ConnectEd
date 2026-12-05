"""Selecting a symbol in the library browser previews it (review §3 #9)."""

from __future__ import annotations

import pytest

import ConnectEd.widgets.window  # noqa: F401  (must precede the library widgets)

from collections.abc import Iterator

from PyQt6.QtCore    import Qt, QRectF
from PyQt6.QtWidgets import QApplication
from PyQt6           import sip

from ConnectEd.app        import ConnectEdApp
from ConnectEd.core.types import Edge, EdgeLoc

from ConnectEd.widgets.library.browser import LibraryBrowser
from ConnectEd.widgets.library.preview import LibraryPreviewScene, LibraryPreviewView

from ConnectEd.domains.hdl.schematic.library import HdlSchematicLibrary

from ConnectEd.widgets.graphics.items.symbol     import SymbolDefinitionItem
from ConnectEd.widgets.graphics.items.symbol_pin import SymbolPinItem


def _definition(name : str, width : float) -> SymbolDefinitionItem:
    definition = SymbolDefinitionItem()
    definition.setName(name)
    definition.setRect(QRectF(0.0, 0.0, width, 60.0))
    pin = SymbolPinItem()
    pin.setParentItem(definition)
    pin.setLoc(EdgeLoc(Edge.LEFT, 20.0))
    return definition


@pytest.fixture
def library(connect_ed_app : ConnectEdApp) -> HdlSchematicLibrary:
    del connect_ed_app
    library = HdlSchematicLibrary()
    library.addSymbols([_definition("and2", 80.0), _definition("or2", 120.0)])
    return library


@pytest.fixture
def browser(
    library       : HdlSchematicLibrary,
    qt_exceptions : list[BaseException],
) -> Iterator[LibraryBrowser]:
    browser = LibraryBrowser(library)
    browser.resize(900, 300)
    # Laid out and sized as when shown, but nothing appears on screen.
    browser.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    browser.show()
    QApplication.processEvents()
    yield browser
    assert qt_exceptions == [], f"errors in Qt callbacks: {qt_exceptions}"
    browser.deleteLater()
    QApplication.processEvents()


def _select(browser : LibraryBrowser, row : int | None) -> None:
    """Select a row of the symbol list as a click does, or clear the selection."""
    symbols = browser._list._list
    if row is None:
        symbols.setCurrentItem(None)
        symbols.clearSelection()
    else:
        symbols.setCurrentRow(row)
    QApplication.processEvents()


def _previewed(browser : LibraryBrowser) -> list[SymbolDefinitionItem]:
    scene = browser._preview._view.scene()
    assert scene is not None
    return [
        item for item in scene.items()
        if isinstance(item, SymbolDefinitionItem)
    ]


def test_selecting_a_symbol_previews_a_copy(
    browser : LibraryBrowser,
    library : HdlSchematicLibrary,
) -> None:
    _select(browser, 0)
    previewed = _previewed(browser)
    assert [item.name() for item in previewed] == ["and2"]
    definition = library.getSymbol("and2")
    assert definition is not None
    assert previewed[0] is not definition, "the library's own definition was shown"
    assert definition.scene() is None, "the library's definition was put in a scene"
    assert previewed[0].rect() == definition.rect()
    pins = [c for c in previewed[0].childItems() if isinstance(c, SymbolPinItem)]
    assert len(pins) == 1, "the preview shows the symbol's pins"


def test_changing_selection_keeps_the_library_definitions(
    browser : LibraryBrowser,
    library : HdlSchematicLibrary,
) -> None:
    _select(browser, 0)
    _select(browser, 1)
    assert [item.name() for item in _previewed(browser)] == ["or2"]
    _select(browser, 0)
    assert [item.name() for item in _previewed(browser)] == ["and2"]
    for definition in library.getSymbols().values():
        assert not sip.isdeleted(definition), f"{definition.name()} was deleted"
        assert definition.scene() is None
        assert definition.rect().height() == 60.0


def test_clearing_the_selection_empties_the_preview(browser : LibraryBrowser) -> None:
    _select(browser, 0)
    _select(browser, None)
    assert _previewed(browser) == []


def test_preview_fits_the_symbol_in_the_view(browser : LibraryBrowser) -> None:
    view = browser._preview._view
    assert isinstance(view, LibraryPreviewView)
    _select(browser, 0)
    narrow = view.transform().m11()
    _select(browser, 1)
    wide = view.transform().m11()
    assert narrow > 0 and wide > 0
    assert wide < narrow, "a wider symbol is drawn at a smaller scale"
    # the whole symbol is inside the viewport
    scene = view.scene()
    assert isinstance(scene, LibraryPreviewScene)
    viewport = view.viewport()
    assert viewport is not None
    shown = view.mapFromScene(scene.symbolRect()).boundingRect()
    assert viewport.rect().contains(shown), f"{shown} is outside {viewport.rect()}"
    # and it is refitted when the pane is resized
    browser.resize(450, 300)
    QApplication.processEvents()
    assert view.transform().m11() < wide, "the preview did not shrink with the pane"
