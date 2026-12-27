"""Menu commands with a library window active (review December #59)."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, QSizeF

from ConnectEd.app       import session, settings
from ConnectEd.scripting import Window

from ConnectEd.domains.hdl.schematic.library_doc import HdlSchematicLibraryDoc

from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.items.symbol    import SymbolDefinitionItem

from .context_menu import _newDiagramView
from .windows      import _new, _settle

# open a dialog, close the application, or change what outlasts the test
_NOT_TRIGGERED = {
    "fileNew", "fileOpen", "fileSaveAs", "fileClose", "fileExit",
    "helpAbout", "aiMcpServer", "aiMcpCopyConfig",
    "windowNext", "windowPrevious",
}


def validateLibraryMenus(window : Window) -> None:
    """Leaves a modified diagram open (validateUnsavedClose discards it)."""
    area    = window.mdiArea()
    actions = window.menuBar()._actions

    # A diagram in which everything can be done, so nothing is greyed out.
    diagram, _view = _newDiagramView(window)
    [diagram_window] = area.docSubjectSubWindows(diagram, diagram._object)
    rect = RectangleItem(QPointF(100, 100), QSizeF(120, 80))
    diagram._object.addItems([rect], undoable=True)
    rect.setSelected(True)
    needs_diagram = [
        actions.editCancel, actions.editUndo, actions.editCut, actions.editCopy,
        actions.editDelete, actions.editDuplicate, actions.editSelectAll,
        actions.editProperties, actions.editQuery,
        actions.editRotateCW, actions.viewZoomAll, actions.placePort,
    ]
    for action in needs_diagram:
        assert action.isEnabled(), f"{action.text()} is off in a diagram"

    # A library, with its window active.
    doc = _new(window, HdlSchematicLibraryDoc)
    assert isinstance(doc, HdlSchematicLibraryDoc)
    symbol = SymbolDefinitionItem()
    symbol.setName("and2")
    symbol.setRect(QRectF(0.0, 0.0, 80.0, 60.0))
    doc._object.addSymbols([symbol])
    [browser] = area.docSubjectSubWindows(doc, doc._object)
    assert area.activeSubWindow() is browser
    for action in needs_diagram:
        assert not action.isEnabled(), f"{action.text()} is on in a library"

    # Save, to a file it already has.
    assert doc.save("menus")
    assert doc.navSetLabel(symbol, "nand2")
    assert doc.isModified()
    actions.fileSave.trigger()
    assert not doc.isModified(), "Save did nothing"
    assert "nand2" in Path(doc.path()).read_text(encoding="utf-8")

    # Every other command that is on works (the caller fails on any error).
    theme = settings().get("display/theme")
    try:
        actions.viewThemeLightMono.trigger()
        assert settings().get("display/theme") == "light_mono"
        actions.viewThemeDark.trigger()
        assert settings().get("display/theme") == "dark"
    finally:
        settings().set("display/theme", theme)
    for name, action in vars(actions).items():
        if name in _NOT_TRIGGERED or name.startswith(("fileOpen", "viewTheme", "_")):
            continue
        if action.isEnabled():
            action.trigger()

    # Going back to the diagram turns its commands on again.
    area.activateSubWindow(diagram_window)
    for action in needs_diagram:
        assert action.isEnabled(), f"{action.text()} stayed off in the diagram"

    # Close closes the library.
    area.activateSubWindow(browser)
    assert actions.fileClose.isEnabled()
    actions.fileClose.trigger()
    assert doc not in session().openDocs()
    _settle()
    area.activateSubWindow(diagram_window)
