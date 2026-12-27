"""Closing, reopening and switching editor windows
(review December #35, #36, #57)."""

from __future__ import annotations

from PyQt6.QtCore    import QCoreApplication, QEvent, QPointF, QRectF, QSizeF
from PyQt6.QtWidgets import QApplication

from ConnectEd.app       import session
from ConnectEd.scripting import Window

from ConnectEd.core.args import knownArgs
from ConnectEd.core.doc  import Doc

from ConnectEd.scripting.qt.modal import withModal

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
from ConnectEd.domains.hdl.schematic.library_doc import HdlSchematicLibraryDoc

from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.items.symbol    import SymbolDefinitionItem
from ConnectEd.widgets.graphics.views.diagram   import DiagramView

from .close import _answer


def _settle() -> None:
    """Let closed windows be deleted, as they are in the event loop."""
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()


def _new(window : Window, cls : type[Doc]) -> Doc:
    doc_type = next(t for t in session().docTypes() if t.cls is cls)
    window.navigator().docNew(doc_type)
    return session().openDocs()[-1]


def _rectangle() -> RectangleItem:
    return RectangleItem(QPointF(20, 20), QSizeF(20, 20))


def validateWindows(window : Window) -> None:
    args = knownArgs()
    dev, args.dev = args.dev, False
    try:
        _validateDiagramWindows(window)
        _validateLibraryWindows(window)
        _validateZoomKept(window)
    finally:
        args.dev = dev


def _validateDiagramWindows(window : Window) -> None:
    area = window.mdiArea()
    doc  = _new(window, HdlSchematicDiagramDoc)
    assert isinstance(doc, HdlSchematicDiagramDoc)
    scene = doc._object

    def windows() -> list:
        return area.docSubjectSubWindows(doc, scene)

    # Close the only window, then reopen it from the navigator.
    [first] = windows()
    assert first.close()
    assert windows() == [], "a closed window is not open, even before it is deleted"
    _settle()
    assert doc.showWindow(scene)
    [first] = windows()

    # Closing one of two views leaves the other's selection handling alone.
    assert doc.newWindow(scene)
    [second] = [w for w in windows() if w is not first]
    item = _rectangle()
    scene.addItems([item], undoable=True)
    assert second.close()
    _settle()
    assert windows() == [first]
    area.activateSubWindow(first)
    actions = window.menuBar()._actions
    item.setSelected(True)
    assert actions.editDelete.isEnabled()
    item.setSelected(False)
    assert not actions.editDelete.isEnabled()
    assert scene.receivers(scene.selectionChanged) >= 2, "the scene and the menus"

    assert doc.save("windows.sch.hdl.ce")
    assert window.navigator().docClose(doc)
    _settle()


def _validateLibraryWindows(window : Window) -> None:
    area = window.mdiArea()
    doc  = _new(window, HdlSchematicLibraryDoc)
    assert isinstance(doc, HdlSchematicLibraryDoc)
    symbol = SymbolDefinitionItem()
    symbol.setName("and2")
    symbol.setRect(QRectF(0.0, 0.0, 80.0, 60.0))
    doc._object.addSymbols([symbol])

    # The library's window reopens after it is closed.
    [browser] = area.docSubjectSubWindows(doc, doc._object)
    assert browser.close()
    _settle()
    assert area.docSubjectSubWindows(doc, doc._object) == []
    assert doc.showWindow(doc._object)

    def edit() -> None:
        assert doc.showWindow(symbol)
        doc._scenes[symbol].addItems([_rectangle()], undoable=True)
        assert not doc.isClean(symbol)

    def closeEditor(choice : str) -> None:
        for editor in area.docSubjectSubWindows(doc, symbol):
            withModal(editor.close, _answer(choice))
        _settle()

    # Two windows on a symbol: only closing the last one asks.
    edit()
    assert doc.newWindow(symbol)
    one, two = area.docSubjectSubWindows(doc, symbol)
    assert two.close()
    _settle()
    assert area.docSubjectSubWindows(doc, symbol) == [one]
    closeEditor("cancel")
    assert area.docSubjectSubWindows(doc, symbol) == [one]
    closeEditor("commit")
    assert area.docSubjectSubWindows(doc, symbol) == []
    assert len(symbol.decorations()) == 1

    # Discarding a second edit does not forget the first, which is committed.
    edit()
    closeEditor("discard")
    assert len(symbol.decorations()) == 1
    assert not doc.isClean(symbol)
    assert doc.isModified()

    # The library closes, asking first.
    results : list[bool] = []
    withModal(
        lambda: results.append(window.navigator().docClose(doc)), _answer("discard")
    )
    assert results == [True]
    assert doc not in session().openDocs()
    _settle()


def _validateZoomKept(window : Window) -> None:
    """Each window keeps its zoom and position, whatever is done to it."""
    area = window.mdiArea()
    docs, subwindows, views = [], [], []

    def place(view : DiagramView) -> tuple[float, int, int]:
        viewport = view.viewport()
        assert viewport is not None
        corner = view.mapToScene(viewport.rect().topLeft())
        return view._zoom, round(corner.x()), round(corner.y())

    def status() -> str:
        return window.statusBar().zoom.text()

    for _ in range(2):
        doc = _new(window, HdlSchematicDiagramDoc)
        [subwindow] = area.docSubjectSubWindows(doc, doc._object)
        view = subwindow.widget()
        assert isinstance(view, DiagramView)
        QApplication.processEvents()
        # It opens on the whole sheet, at its full size.
        opened = place(view)
        view.viewZoomSheet()
        assert opened == place(view)
        docs.append(doc)
        subwindows.append(subwindow)
        views.append(view)

    a, b = subwindows
    for view, zoom in zip(views, (2.0, 3.0), strict=True):
        view._zoomAbs(zoom)
        view.centerOn(400, 300)
    area.activateSubWindow(b)
    QApplication.processEvents()
    kept = [place(view) for view in views]

    steps = {
        "switch to the first"  : lambda: area.activateSubWindow(a),
        "switch to the second" : lambda: area.activateSubWindow(b),
        "next"                 : area.nextSubWindow,
        "previous"             : area.previousSubWindow,
        "restore down"         : b.showNormal,
        "minimize"             : b.showMinimized,
        "restore"              : b.showNormal,
        "maximize"             : b.showMaximized,
    }
    for name, step in steps.items():
        step()
        QApplication.processEvents()
        assert [place(view) for view in views] == kept, name
        shown = "200.00%" if area.activeSubWindow() is a else "300.00%"
        assert status() == shown, f"{name}: the status bar shows {status()}"

    for doc in docs:
        assert window.navigator().docClose(doc)
    _settle()
