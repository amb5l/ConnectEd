"""Closing modified documents: Save, Discard and Cancel, for one document and on quit."""

from __future__ import annotations

import os

from collections.abc import Callable

from PyQt6.QtCore import QPointF, QSizeF

from ConnectEd.app       import session
from ConnectEd.scripting import Window

from ConnectEd.core.args import knownArgs

from ConnectEd.scripting.qt.modal                import activeModal, withModal
from ConnectEd.widgets.dialogs.unsaved_changes   import UnsavedChangesDialog
from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
from ConnectEd.widgets.graphics.items.rectangle  import RectangleItem


def _answer(choice : str) -> Callable[[], None]:
    """Modal handler: assert the unsaved-changes prompt, then press a button."""
    def onModal() -> None:
        modal = activeModal()
        assert isinstance(modal, UnsavedChangesDialog), (
            f"expected UnsavedChangesDialog, got {type(modal).__name__}"
        )
        button = {
            "save"    : modal._commit_button,
            "commit"  : modal._commit_button,
            "discard" : modal._discard_button,
            "cancel"  : modal._cancel_button,
        }[choice]
        button.click()
    return onModal


def _docClose(window : Window, doc : HdlSchematicDiagramDoc, choice : str) -> bool:
    result : list[bool] = []
    withModal(lambda: result.append(window.navigator().docClose(doc)), _answer(choice))
    assert len(result) == 1
    return result[0]


def _addRectangle(doc : HdlSchematicDiagramDoc) -> None:
    doc._object.addItems(
        [RectangleItem(QPointF(100, 100), QSizeF(40, 40))], undoable=True
    )


def _newModifiedDiagram(window : Window) -> HdlSchematicDiagramDoc:
    doc_type = next(
        t for t in session().docTypes() if t.cls is HdlSchematicDiagramDoc
    )
    window.navigator().docNew(doc_type)
    doc = session().openDocs()[-1]
    assert isinstance(doc, HdlSchematicDiagramDoc)
    _addRectangle(doc)
    assert doc.isModified()
    return doc


def _rectangleCount(doc : HdlSchematicDiagramDoc) -> int:
    return sum(isinstance(item, RectangleItem) for item in doc._object.items())


def _discardAll(window : Window) -> None:
    for doc in session().openDocs():
        if doc.isModified():
            assert isinstance(doc, HdlSchematicDiagramDoc)
            assert _docClose(window, doc, "discard")
        else:
            assert window.navigator().docClose(doc)
    assert session().openDocs() == []


def validateUnsavedClose(window : Window) -> None:
    """Run in the scripted GUI test's working directory (a temporary one).

    Scripts run with ``--dev``, which skips the prompt, so this turns
    developer mode off while it runs.
    """
    args = knownArgs()
    dev, args.dev = args.dev, False
    try:
        _validateUnsavedClose(window)
    finally:
        args.dev = dev
    # Developer mode: a modified document closes without a prompt.
    if dev:
        doc = _newModifiedDiagram(window)
        assert window.navigator().docClose(doc)
        assert doc not in session().openDocs()


def _validateUnsavedClose(window : Window) -> None:
    _discardAll(window)

    # Cancel: the document stays open and modified.
    doc = _newModifiedDiagram(window)
    assert not _docClose(window, doc, "cancel")
    assert doc in session().openDocs()
    assert doc.isModified()

    # Save: written to its file, then closed. Reloading shows the edit.
    path = os.path.abspath(f"close_test{session().docTypeForDoc(doc).fileExt}")
    assert session().saveAs(doc, path)
    assert not doc.isModified()
    _addRectangle(doc)
    assert doc.isModified()
    assert _docClose(window, doc, "save")
    assert doc not in session().openDocs()
    reloaded = session().load(path)
    assert isinstance(reloaded, HdlSchematicDiagramDoc)
    assert _rectangleCount(reloaded) == 2
    # A clean document closes without a prompt.
    assert not reloaded.isModified()
    assert window.navigator().docClose(reloaded)

    # Discard: closed, file untouched.
    doc = _newModifiedDiagram(window)
    assert _docClose(window, doc, "discard")
    assert doc not in session().openDocs()

    # Quit with a modified document, then Cancel: the window stays open.
    doc = _newModifiedDiagram(window)
    withModal(window.close, _answer("cancel"))
    assert window.isVisible()
    assert doc in session().openDocs()

    _discardAll(window)
