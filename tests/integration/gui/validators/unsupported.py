"""State diagrams: New and Open explain they are not supported yet."""

from __future__ import annotations

import os

import ConnectEd.domains.hdl.fsm.diagram_doc as fsm

from PyQt6.QtWidgets import QMessageBox

from ConnectEd.app       import session
from ConnectEd.scripting import Window

from ConnectEd.scripting.qt.modal import activeModal, withModal

MESSAGE = "State Diagrams are not currently supported."


def _expectMessage(action : object) -> None:
    """Run ``action``; it must show MESSAGE, which is then dismissed."""
    shown : list[str] = []

    def onModal() -> None:
        modal = activeModal()
        assert isinstance(modal, QMessageBox), (
            f"expected a message box, got {type(modal).__name__}"
        )
        shown.append(modal.text())
        modal.accept()

    withModal(action, onModal)  # type: ignore[arg-type]
    assert shown == [MESSAGE], f"expected {MESSAGE!r}, got {shown}"


def validateUnsupportedDocs(window : Window) -> None:
    """Run in the scripted GUI test's working directory (a temporary one)."""
    before = session().openDocs()

    # New, as File > New and the Navigator menus do
    _expectMessage(lambda: window.navigator().docNew(fsm.DOC_TYPE))
    assert session().openDocs() == before, "no document was created"

    # Open a state diagram file
    path = os.path.abspath(f"machine{fsm.DOC_TYPE.fileExt}")
    with open(path, "w", encoding="utf-8") as file:
        file.write("<HdlStateDiagram/>\n")
    _expectMessage(lambda: window.navigator().docLoad(path))
    assert session().openDocs() == before, "no document was opened"
