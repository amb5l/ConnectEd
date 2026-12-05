"""A symbol edited in the symbol editor is taken back whole (review §3 #27, #28)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the item modules)

import pytest

from collections.abc import Iterator

from PyQt6.QtCore    import QByteArray, QPointF, QRectF, QXmlStreamWriter
from PyQt6.QtWidgets import QGraphicsItem

from ConnectEd.app        import ConnectEdApp
from ConnectEd.core.types import DataKind, Edge, EdgeLoc

from ConnectEd.domains.hdl.schematic.symbols import SymbolsMixin

from ConnectEd.widgets.graphics.items.line       import LineItem
from ConnectEd.widgets.graphics.items.rectangle  import RectangleItem
from ConnectEd.widgets.graphics.items.symbol     import SymbolDefinitionItem, isDecoration
from ConnectEd.widgets.graphics.items.symbol_pin import SymbolPinItem
from ConnectEd.widgets.graphics.items.text       import TextItem
from ConnectEd.widgets.graphics.scenes.symbol    import SymbolScene


class Library(SymbolsMixin):
    def __init__(self) -> None:
        self.initSymbols()


def _symbol(name : str) -> SymbolDefinitionItem:
    """An 80 by 60 symbol with a pin, a line and a text inside it."""
    definition = SymbolDefinitionItem()
    definition.setName(name)
    definition.setRect(QRectF(0.0, 0.0, 80.0, 60.0))
    pin = SymbolPinItem()
    pin.setName("a")
    pin.setParentItem(definition)
    pin.setLoc(EdgeLoc(Edge.LEFT, 20.0))
    LineItem(QPointF(10, 10), QPointF(40, 30)).setParentItem(definition)
    TextItem("AND", pos=QPointF(5, 5)).setParentItem(definition)
    return definition


@pytest.fixture
def library(connect_ed_app : ConnectEdApp) -> Library:
    del connect_ed_app
    library = Library()
    library.addSymbols([_symbol("and2"), _symbol("or2"), _symbol("xor2")])
    return library


@pytest.fixture
def editor(
    library       : Library,
    qt_exceptions : list[BaseException],
) -> Iterator[SymbolScene]:
    """The symbol editor's scene, open on and2."""
    scene = SymbolScene.forEditing(library.getSymbols()["and2"])
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()
    assert qt_exceptions == []


def _xml(item : SymbolDefinitionItem) -> str:
    data = QByteArray()
    item.toXml(QXmlStreamWriter(data))
    return bytes(data.data()).decode("utf-8")


def _beside(scene : SymbolScene) -> list[QGraphicsItem]:
    """The graphics at the top level of the scene, in the order added."""
    order = scene._addOrder()
    return sorted(
        (
            item for item in scene.items()
            if item.parentItem() is None and isDecoration(item)
        ),
        key = lambda item : order[item],
    )


def _kinds(items : list[QGraphicsItem]) -> list[str]:
    return [type(item).__name__ for item in items]


def test_opening_lifts_the_graphics_out_beside_the_symbol(
    library : Library,
    editor  : SymbolScene,
) -> None:
    original = library.getSymbols()["and2"]
    edited   = editor.symbol()
    assert edited is not None and edited is not original, "a copy is edited"
    assert edited.decorations() == []
    assert _kinds(_beside(editor)) == ["LineItem", "TextItem"]
    assert editor.undo_stack.isClean(), "opening is not an edit"
    assert _kinds(original.decorations()) == ["LineItem", "TextItem"], \
        "the library's symbol is untouched"


def test_an_unedited_symbol_is_taken_back_unchanged(
    library : Library,
    editor  : SymbolScene,
) -> None:
    original = library.getSymbols()["and2"]
    before   = _xml(original)
    assert _xml(editor.editedSymbol()) == before
    library.commitSymbol(original, editor)
    assert _xml(original) == before


def test_graphics_drawn_in_the_editor_are_saved(
    library : Library,
    editor  : SymbolScene,
) -> None:
    """#27: they are beside the symbol, and only the symbol was copied back."""
    original = library.getSymbols()["and2"]
    drawn    = RectangleItem(QPointF(20, 20), QPointF(60, 40))
    editor.addItems([drawn], undoable=True)
    editor.editDelete([_beside(editor)[1]], undoable=True)   # the text
    assert _kinds(_beside(editor)) == ["LineItem", "RectangleItem"]

    library.commitSymbol(original, editor)
    assert _kinds(original.decorations()) == ["LineItem", "RectangleItem"]
    saved = original.decorations()[1]
    assert saved is not drawn and saved.pos() == drawn.pos()
    assert drawn.scene() is editor, "the editor keeps what it shows"

    again = SymbolScene.forEditing(original)
    try:
        assert _kinds(_beside(again)) == ["LineItem", "RectangleItem"]
        assert _xml(again.editedSymbol()) == _xml(original)
    finally:
        again.undo_stack.clear()


def test_graphics_are_saved_relative_to_a_symbol_that_was_moved(
    library : Library,
    editor  : SymbolScene,
) -> None:
    original = library.getSymbols()["and2"]
    before   = _xml(original)
    edited   = editor.symbol()
    assert edited is not None
    for item in [edited, *_beside(editor)]:
        item.moveBy(100.0, 40.0)
    library.commitSymbol(original, editor)
    assert _xml(original) == before, "moving everything together changes nothing"


def test_properties_and_labels_are_taken_back(
    library : Library,
    editor  : SymbolScene,
) -> None:
    """#28: only the outline and pins were copied back."""
    original = library.getSymbols()["and2"]
    edited   = editor.symbol()
    assert edited is not None
    edited.setVhdlLibrary("unisim")
    label = edited.labelAdd(edited.properties["Name"])
    label.setPos(QPointF(33.0, 44.0))
    custom = edited.propertyAdd("Vendor", DataKind.STR, "acme")
    assert custom is not None
    edited.labelAdd(custom).setPos(QPointF(7.0, 70.0))

    library.commitSymbol(original, editor)
    assert original.vhdlLibrary() == "unisim"
    assert [label_.pos() for label_ in original.labelItems(original.properties["Name"])] \
        == [label_.pos() for label_ in edited.labelItems(edited.properties["Name"])]
    assert QPointF(33.0, 44.0) in [
        label_.pos() for label_ in original.labelItems(original.properties["Name"])
    ]
    assert original.properties["Vendor"].value() == "acme"
    assert [label_.pos() for label_ in original.labelItems(original.properties["Vendor"])] \
        == [QPointF(7.0, 70.0)]
    assert _xml(original) == _xml(editor.editedSymbol())

    # and a second commit does not pile labels up
    library.commitSymbol(original, editor)
    assert _xml(original) == _xml(editor.editedSymbol())


def test_a_renamed_symbol_is_renamed_in_its_library(
    library : Library,
    editor  : SymbolScene,
) -> None:
    original = library.getSymbols()["and2"]
    edited   = editor.symbol()
    assert edited is not None
    edited.setName("nand2")
    library.commitSymbol(original, editor)
    assert original.name() == "nand2"
    assert list(library.getSymbols()) == ["nand2", "or2", "xor2"], "in its old place"
    assert library.getSymbol("nand2") is original
    assert library.getSymbol("and2") is None


def test_a_name_that_is_taken_is_refused_and_the_rest_is_kept(
    library : Library,
    editor  : SymbolScene,
) -> None:
    original = library.getSymbols()["and2"]
    edited   = editor.symbol()
    assert edited is not None
    edited.setName("or2")
    edited.setVhdlLibrary("unisim")
    library.commitSymbol(original, editor)
    assert original.name() == "and2"
    assert original.vhdlLibrary() == "unisim"
    assert list(library.getSymbols()) == ["and2", "or2", "xor2"]
    assert library.getSymbol("or2") is not original


def test_rename(library : Library) -> None:
    symbol = library.getSymbols()["or2"]
    library.renSymbol(symbol, "or2")       # no change
    library.renSymbol(symbol, "nor2")
    assert symbol.name() == "nor2"
    assert list(library.getSymbols()) == ["and2", "nor2", "xor2"]
    with pytest.raises(ValueError, match="already exists"):
        library.renSymbol(symbol, "and2")
    assert symbol.name() == "nor2"
