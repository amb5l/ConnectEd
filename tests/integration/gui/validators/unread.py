"""Files with things that ConnectEd cannot read: Open says so, and Save asks."""

from __future__ import annotations

import os

from collections.abc import Callable
from pathlib         import Path

from PyQt6.QtCore    import QTimer
from PyQt6.QtWidgets import QMessageBox

from ConnectEd.app       import session
from ConnectEd.scripting import Window

from ConnectEd.core.args import knownArgs

from ConnectEd.scripting.qt.modal                import activeModal, withModal
from ConnectEd.widgets.dialogs.unsaved_changes   import UnsavedChangesDialog
from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from .close import _addRectangle

CONTENTS = """<ConnectEd Version="99">
<HdlSchematicDiagram Name="future" Sheet_Name="A4 (landscape)" Sheet_Width="1169"
 Sheet_Height="827" Margin="10" Border="1">
<Hologram Name="h"/>
</HdlSchematicDiagram>
</ConnectEd>
"""


def _press(label : str) -> None:
    modal = activeModal()
    assert isinstance(modal, QMessageBox), (
        f"expected a message box, got {type(modal).__name__}"
    )
    assert "Hologram" in modal.text() and "newer version" in modal.text()
    buttons = {button.text().replace("&", "") : button for button in modal.buttons()}
    assert label in buttons, f"no {label!r} in {list(buttons)}"
    buttons[label].click()


def _pressing(label : str) -> Callable[[], None]:
    return lambda: _press(label)


def validateUnreadContents(window : Window) -> None:
    """Run in the scripted GUI test's working directory (a temporary one).

    Scripts run with ``--dev``, which closes without asking, so this turns
    developer mode off while it runs.
    """
    args = knownArgs()
    dev, args.dev = args.dev, False
    try:
        _validateUnreadContents(window)
    finally:
        args.dev = dev


def _validateUnreadContents(window : Window) -> None:
    path = Path(os.path.abspath("future.sch.hdl.ce"))
    path.write_text(CONTENTS, encoding="utf-8")
    navigator = window.navigator()

    # Open says what was not read, and opens the document
    withModal(lambda: navigator.docLoad(str(path)), _pressing("OK"))
    doc = session().openDocForPath(str(path))
    assert isinstance(doc, HdlSchematicDiagramDoc)
    _addRectangle(doc)

    # Save, then Cancel: nothing is written
    withModal(lambda: navigator.docSave(doc), _pressing("Cancel"))
    assert path.read_text(encoding="utf-8") == CONTENTS

    # Close, Save, then Cancel: it stays open
    def saveThenCancel() -> None:
        modal = activeModal()
        assert isinstance(modal, UnsavedChangesDialog)
        cancelWhenAsked()
        modal._commit_button.click()

    def cancelWhenAsked() -> None:
        # the message box opens once the dialog has closed
        modal = activeModal()
        if isinstance(modal, QMessageBox):
            asked.append(modal.text())
            modal.reject()
        elif not closed:
            QTimer.singleShot(10, cancelWhenAsked)

    closed : list[bool] = []
    asked  : list[str]  = []
    withModal(lambda: closed.append(navigator.docClose(doc)), saveThenCancel)
    assert len(asked) == 1 and "Hologram" in asked[0]
    assert closed == [False] and doc in session().openDocs()
    assert path.read_text(encoding="utf-8") == CONTENTS

    # Save Anyway writes the file, and there is nothing left to ask about
    withModal(lambda: navigator.docSave(doc), _pressing("Save Anyway"))
    text = path.read_text(encoding="utf-8")
    assert "Hologram" not in text and '<ConnectEd Version="1">' in text
    assert not doc.isModified()
    navigator.docSave(doc)
    assert navigator.docClose(doc)
