"""A rename in the navigator is an unsaved change, and is saved
(review December #66)."""

import ConnectEd.widgets.window  # noqa: F401  (must precede the item modules)

import pytest

from types           import SimpleNamespace
from collections.abc import Iterator
from pathlib         import Path

from PyQt6.QtCore    import Qt, QRectF
from PyQt6.QtWidgets import QLineEdit

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.doc     import Doc, DocBinding
from ConnectEd.core.session import releaseUndoStacks

from ConnectEd.domains.hdl.schematic import diagram_doc, library_doc

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
from ConnectEd.domains.hdl.schematic.library_doc import HdlSchematicLibraryDoc
from ConnectEd.widgets.graphics.items.symbol     import SymbolDefinitionItem
from ConnectEd.widgets.graphics.scenes.symbol    import SymbolScene
from ConnectEd.widgets.window.navigator.delegate import NavItemDelegate
from ConnectEd.widgets.window.navigator.types    import NavItem, NavModel

AnyDoc = HdlSchematicDiagramDoc | HdlSchematicLibraryDoc


@pytest.fixture(params=[HdlSchematicDiagramDoc, HdlSchematicLibraryDoc],
                ids=["diagram", "library"])
def doc(
    request        : pytest.FixtureRequest,
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    monkeypatch    : pytest.MonkeyPatch,
) -> Iterator[AnyDoc]:
    area   = SimpleNamespace(
        docSubjectSubWindows=lambda *_: [], onSubWindowsChanged=lambda: None
    )
    window = SimpleNamespace(mdiArea=lambda: area)
    for module in (diagram_doc, library_doc):
        monkeypatch.setattr(module, "window", lambda: window)
    monkeypatch.setattr(
        "ConnectEd.widgets.window.navigator.delegate.window", lambda: window,
        raising=False
    )
    doc    = request.param("top")
    symbol = SymbolDefinitionItem()
    symbol.setName("and2")
    symbol.setRect(QRectF(0.0, 0.0, 80.0, 60.0))
    doc._object.addSymbols([symbol])
    yield doc
    releaseUndoStacks(doc)
    assert qt_exceptions == []


def _symbol(doc : AnyDoc) -> SymbolDefinitionItem:
    [symbol] = doc._object.getSymbols().values()
    return symbol


def test_a_new_document_is_clean_and_shows_its_name(doc : AnyDoc) -> None:
    assert not doc.isModified()
    assert doc.name() == doc._object.name() == "top"
    assert doc.navDisplayLabel(doc._object) == "top"


def test_a_rename_is_unsaved_until_saved(doc : AnyDoc, tmp_path : Path) -> None:
    path = str(tmp_path / "top.xml")
    assert doc.save(path) and not doc.isModified()
    assert doc.navSetLabel(doc._object, "alu")
    assert doc.isModified()
    assert doc.name() == "alu" and doc.navDisplayLabel(doc._object) == "alu*"
    assert doc.save() and not doc.isModified()
    loaded = type(doc).load(path)
    assert loaded is not None
    assert loaded.name() == loaded._object.name() == "alu"
    assert not loaded.isModified()
    assert "alu" in loaded.windowTitle(loaded._object)


def test_a_failed_save_keeps_a_rename_unsaved(
    doc : AnyDoc, tmp_path : Path, monkeypatch : pytest.MonkeyPatch
) -> None:
    doc.navSetLabel(doc._object, "alu")
    def _boom(*_args : object) -> None:
        raise RuntimeError("simulated failure while writing")
    monkeypatch.setattr(type(doc), "toXml", _boom)
    assert not doc.save(str(tmp_path / "top.xml"))
    assert doc.isModified()


@pytest.mark.parametrize("name", ["top", ""])
def test_the_same_or_no_name_changes_nothing(doc : AnyDoc, name : str) -> None:
    assert not doc.navSetLabel(doc._object, name)
    assert not doc.navSetLabel(_symbol(doc), "")
    assert doc.name() == "top" and _symbol(doc).name() == "and2"
    assert not doc.isModified()


def test_renaming_a_symbol_is_unsaved(doc : AnyDoc) -> None:
    assert doc.navSetLabel(_symbol(doc), "nand2")
    assert doc.isModified()


def test_an_open_symbol_editor_keeps_the_new_name(
    doc : AnyDoc, tmp_path : Path
) -> None:
    symbol = _symbol(doc)
    scene  = SymbolScene.forEditing(symbol)
    doc._scenes[symbol] = scene
    assert doc.navSetLabel(symbol, "nand2")
    doc._object.commitSymbol(symbol, scene)  # took the old name back
    assert symbol.name() == "nand2"
    assert list(doc._object.getSymbols()) == ["nand2"]


def test_saving_shows_the_document_as_saved(
    doc : AnyDoc, tmp_path : Path, connect_ed_app : ConnectEdApp
) -> None:
    shown : list[str] = []
    connect_ed_app.session().docChanged.connect(
        lambda d: shown.append(d.navDisplayLabel(d._object))
    )
    doc.navSetLabel(doc._object, "alu")
    assert shown[-1] == "alu*"
    doc.save(str(tmp_path / "top.xml"))
    assert shown[-1] == "alu"


# --- the navigator's row ------------------------------------------------------

def _row(doc : Doc) -> tuple[NavModel, NavItem, NavItemDelegate, QLineEdit]:
    model = NavModel()
    item  = NavItem(doc.navDisplayLabel(doc._object))
    item.setData(DocBinding(doc, doc._object), Qt.ItemDataRole.UserRole)
    model.appendRow(item)
    delegate = NavItemDelegate()
    editor   = QLineEdit()
    delegate.setEditorData(editor, item.index())
    return model, item, delegate, editor


def test_editing_a_row_leaves_out_the_asterisk(doc : AnyDoc) -> None:
    doc.navSetLabel(doc._object, "alu")
    model, item, delegate, editor = _row(doc)
    assert item.text() == "alu*" and editor.text() == "alu"
    delegate.setModelData(editor, model, item.index())
    assert doc.name() == "alu" and item.text() == "alu*"


def test_renaming_a_row_leaves_its_text_to_the_document(
    doc : AnyDoc, connect_ed_app : ConnectEdApp
) -> None:
    model, item, delegate, editor = _row(doc)
    connect_ed_app.session().docChanged.connect(
        lambda d: item.setText(d.navDisplayLabel(d._object))
    )
    editor.setText("alu")
    delegate.setModelData(editor, model, item.index())
    assert item.text() == "alu*"
