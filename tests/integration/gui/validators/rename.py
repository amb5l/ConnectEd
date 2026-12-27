"""Renaming in the navigator (review December #66)."""

from __future__ import annotations

from PyQt6.QtCore    import Qt
from PyQt6.QtWidgets import QApplication, QLineEdit
from PyQt6.QtTest    import QTest

from ConnectEd.app       import session
from ConnectEd.scripting import Window

from ConnectEd.core.args import knownArgs
from ConnectEd.core.doc  import Doc

from ConnectEd.scripting.qt.modal import withModal

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
from ConnectEd.domains.hdl.schematic.library_doc import HdlSchematicLibraryDoc

from .close   import _answer
from .windows import _new, _settle


def _rename(window : Window, doc : Doc, name : str | None) -> None:
    """Edit a document's row and press Enter, first typing a name if given."""
    navigator = window.navigator()
    item = navigator._docNavItem(doc)
    assert item is not None
    navigator.setCurrentIndex(item.index())
    navigator.edit(item.index())
    editor = navigator.indexWidget(item.index()) or navigator.findChild(QLineEdit)
    assert isinstance(editor, QLineEdit)
    assert editor.text() == doc.name(), "the editor has more than the name in it"
    if name is not None:
        editor.selectAll()
        QTest.keyClicks(editor, name)
    QTest.keyClick(editor, Qt.Key.Key_Return)
    QApplication.processEvents()


def _shown(window : Window, doc : Doc) -> str:
    item = window.navigator()._docNavItem(doc)
    assert item is not None
    return item.text()


def validateRename(window : Window) -> None:
    args = knownArgs()
    dev, args.dev = args.dev, False
    try:
        for cls in (HdlSchematicDiagramDoc, HdlSchematicLibraryDoc):
            _validateRename(window, cls)
    finally:
        args.dev = dev


def _validateRename(window : Window, cls : type[Doc]) -> None:
    doc = _new(window, cls)
    path = f"rename_{cls.__name__}"
    assert doc.save(path)
    assert _shown(window, doc) == doc.name()

    # Enter without typing changes nothing.
    name = doc.name()
    _rename(window, doc, None)
    assert doc.name() == name and not doc.isModified()

    _rename(window, doc, "alu")
    assert doc.name() == "alu" and _shown(window, doc) == "alu*"
    _rename(window, doc, "fpu")  # the asterisk is not part of the name
    assert doc.name() == "fpu" and _shown(window, doc) == "fpu*"
    [subwindow] = window.navigator()._subwindowsForDoc(doc)
    assert subwindow.windowTitle().startswith("fpu - ")

    # Closing asks, and saving keeps the new name.
    path = doc.path()
    withModal(lambda: window.navigator().docClose(doc), _answer("cancel"))
    assert doc in session().openDocs()
    window.navigator().docSave(doc)
    assert _shown(window, doc) == "fpu", "saved, but still marked as changed"
    assert window.navigator().docClose(doc)
    _settle()
    loaded = window.navigator().docLoad(path, report=False)
    assert loaded is not None
    assert _shown(window, loaded) == "fpu"
    assert window.navigator().docClose(loaded)
    _settle()
