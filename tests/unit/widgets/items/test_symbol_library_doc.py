"""The symbol library document: loading, renaming and unsaved changes
(review §3 #29)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the item modules)

import pytest

from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF

from ConnectEd.app        import ConnectEdApp
from ConnectEd.core.types import Edge, EdgeLoc
from ConnectEd.core.xml   import xmlText

from ConnectEd.domains.hdl.schematic.library_doc import HdlSchematicLibraryDoc
from ConnectEd.domains.hdl.schematic.symbols     import SymbolsMixin

from ConnectEd.widgets.graphics.items.line       import LineItem
from ConnectEd.widgets.graphics.items.symbol     import SymbolDefinitionItem, \
                                                        SymbolInstanceItem
from ConnectEd.widgets.graphics.items.symbol_pin import SymbolPinItem
from ConnectEd.widgets.graphics.scenes.diagram   import DiagramScene
from ConnectEd.widgets.graphics.scenes.symbol    import SymbolScene


def _symbol(name : str) -> SymbolDefinitionItem:
    definition = SymbolDefinitionItem()
    definition.setName(name)
    definition.setRect(QRectF(0.0, 0.0, 80.0, 60.0))
    pin = SymbolPinItem()
    pin.setName("a")
    pin.setParentItem(definition)
    pin.setLoc(EdgeLoc(Edge.LEFT, 20.0))
    LineItem(QPointF(10, 10), QPointF(40, 30)).setParentItem(definition)
    return definition


@pytest.fixture
def doc(connect_ed_app : ConnectEdApp) -> HdlSchematicLibraryDoc:
    del connect_ed_app
    doc = HdlSchematicLibraryDoc("gates")
    doc._object.addSymbols([_symbol("and2"), _symbol("or2")])
    return doc


def test_a_saved_library_loads_with_its_name_and_symbols(
    doc      : HdlSchematicLibraryDoc,
    tmp_path : Path,
) -> None:
    """Loading returned an empty library called Untitled."""
    path = str(tmp_path / "gates.xml")
    assert doc.save(path)
    loaded = HdlSchematicLibraryDoc.load(path)
    assert loaded is not None
    assert loaded.name() == "gates"
    assert list(loaded._object.getSymbols()) == ["and2", "or2"]
    assert xmlText(loaded) == xmlText(doc)
    symbol = loaded._object.getSymbols()["and2"]
    assert symbol.rect() == QRectF(0.0, 0.0, 80.0, 60.0)
    assert len(symbol.decorations()) == 1


def test_a_committed_symbol_is_not_clean_until_saved(
    doc      : HdlSchematicLibraryDoc,
    tmp_path : Path,
) -> None:
    """The check looked for the symbol's name in a set of symbols."""
    symbol = doc._object.getSymbols()["and2"]
    other  = doc._object.getSymbols()["or2"]
    assert doc.isClean(symbol) and doc.isClean(doc._object)
    doc._modified.add(symbol)   # as commit does
    assert not doc.isClean(symbol)
    assert doc.isClean(other)
    assert not doc.isClean(doc._object)
    assert doc.save(str(tmp_path / "gates.xml"))
    assert doc.isClean(symbol) and doc.isClean(doc._object)


def test_renaming_a_symbol_in_the_navigator_keeps_the_library_in_step(
    doc : HdlSchematicLibraryDoc,
) -> None:
    symbol = doc._object.getSymbols()["and2"]
    assert doc.navSetLabel(symbol, "nand2") is True
    assert symbol.name() == "nand2"
    assert list(doc._object.getSymbols()) == ["nand2", "or2"]
    assert not doc.isClean(symbol), "a rename is a change to save"
    assert doc.navSetLabel(symbol, "nand2") is False, "no change"


def test_a_name_that_is_taken_is_refused_in_the_navigator(
    doc         : HdlSchematicLibraryDoc,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    told : list[str] = []
    monkeypatch.setattr(
        "ConnectEd.domains.hdl.schematic.library_doc.showMessage", told.append
    )
    symbol = doc._object.getSymbols()["and2"]
    assert doc.navSetLabel(symbol, "or2") is False
    assert symbol.name() == "and2"
    assert list(doc._object.getSymbols()) == ["and2", "or2"]
    assert told == ["There is already a symbol 'or2'"]


def test_a_rename_refused_on_commit_is_shown_and_undone_in_the_editor(
    doc           : HdlSchematicLibraryDoc,
    qt_exceptions : list[BaseException],
    monkeypatch   : pytest.MonkeyPatch,
) -> None:
    told : list[str] = []
    monkeypatch.setattr(
        "ConnectEd.domains.hdl.schematic.symbols.showMessage", told.append
    )
    library : SymbolsMixin = doc._object
    symbol = library.getSymbols()["and2"]
    scene  = SymbolScene.forEditing(symbol)
    try:
        edited = scene.symbol()
        assert edited is not None
        edited.setName("or2")
        edited.setVhdlLibrary("unisim")
        library.commitSymbolAndTell(symbol, scene)
        assert symbol.name() == "and2" and symbol.vhdlLibrary() == "unisim"
        assert edited.name() == "and2", "the editor shows the name it still has"
        assert told == [
            "Symbol 'and2' was not renamed: there is already a symbol 'or2'"
        ]
        told.clear()
        library.commitSymbolAndTell(symbol, scene)
        assert told == [], "nothing to say the second time"
    finally:
        scene.undo_stack.clear()
    assert qt_exceptions == []


def test_renaming_a_symbol_renames_its_instances_in_the_diagram(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> None:
    """An instance finds its symbol by name when the diagram is loaded."""
    del connect_ed_app
    scene = DiagramScene(fresh=False)
    try:
        scene.addSymbols([_symbol("and2"), _symbol("or2")])
        placed : dict[str, SymbolInstanceItem] = {}
        for key, name in (("first", "and2"), ("second", "and2"), ("other", "or2")):
            instance = SymbolInstanceItem()
            instance.syncFromDefinition(scene.getSymbols()[name], inherent=True)
            scene.addItem(instance)
            placed[key] = instance
        assert placed["first"].name() == "and2"

        scene.renSymbol(scene.getSymbols()["and2"], "nand2")
        assert list(scene.getSymbols()) == ["nand2", "or2"]
        assert placed["first"].name() == placed["second"].name() == "nand2"
        assert placed["other"].name() == "or2"
    finally:
        scene.undo_stack.clear()
    assert qt_exceptions == []
