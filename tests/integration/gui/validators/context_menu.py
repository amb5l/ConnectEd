"""Diagram context menu: Rotate CW/CCW act on the items under the cursor."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QSizeF
from PyQt6.QtGui  import QContextMenuEvent

from ConnectEd.app       import session
from ConnectEd.scripting import Window

from ConnectEd.widgets.menu import Menu

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
from ConnectEd.widgets.graphics.items.rectangle  import RectangleItem
from ConnectEd.widgets.graphics.views.diagram    import DiagramView


def _newDiagramView(window : Window) -> tuple[HdlSchematicDiagramDoc, DiagramView]:
    doc_type = next(
        t for t in session().docTypes() if t.cls is HdlSchematicDiagramDoc
    )
    window.navigator().docNew(doc_type)
    doc = session().openDocs()[-1]
    assert isinstance(doc, HdlSchematicDiagramDoc)
    subwindows = window.navigator()._subwindowsForDoc(doc)
    assert len(subwindows) == 1, "New should open one editor"
    view = subwindows[0].widget()
    assert isinstance(view, DiagramView)
    return doc, view


def _contextMenuAction(view : DiagramView, spos : QPointF, text : str) -> None:
    """Open the view's context menu at a scene point and trigger an action."""
    menus : list[Menu] = []
    exec_ = Menu.exec
    Menu.exec = lambda self, *args, **kwargs: menus.append(self)  # type: ignore[method-assign, assignment, misc]
    try:
        vpos = view.mapFromScene(spos)
        viewport = view.viewport()
        assert viewport is not None
        view.contextMenuEvent(QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse, vpos, viewport.mapToGlobal(vpos)
        ))
    finally:
        Menu.exec = exec_  # type: ignore[method-assign]
    assert len(menus) == 1, "the context menu was not shown"
    actions = [a for a in menus[0].actions() if a.text() == text]
    assert len(actions) == 1, (
        f"no {text!r} in the context menu: {[a.text() for a in menus[0].actions()]}"
    )
    actions[0].trigger()


def _onBody(item : RectangleItem) -> QPointF:
    """A point on the item clear of its grips (corners, edge middles, centre)."""
    r = item.sceneBoundingRect()
    return r.topLeft() + QPointF(r.width() / 4, r.height() / 4)


def validateContextRotate(window : Window) -> None:
    """Leaves a modified diagram open (validateUnsavedClose discards it)."""
    doc, view = _newDiagramView(window)
    scene = doc._object

    # one unselected item: it rotates about its own origin
    rect = RectangleItem(QPointF(100, 100), QSizeF(120, 80))
    scene.addItems([rect], undoable=True)
    steps = scene.undo_stack.count()
    _contextMenuAction(view, _onBody(rect), "Rotate CW")
    assert rect.rotation() == 90.0, f"Rotate CW left rotation {rect.rotation()}"
    assert scene.undo_stack.count() == steps + 1
    _contextMenuAction(view, _onBody(rect), "Rotate CCW")
    assert rect.rotation() == 0.0, f"Rotate CCW left rotation {rect.rotation()}"

    # a selection of two: they rotate together about the cursor
    other = RectangleItem(QPointF(300, 100), QSizeF(120, 80))
    scene.addItems([other], undoable=True)
    rect.setSelected(True)
    other.setSelected(True)
    before = rect.pos(), other.pos()
    _contextMenuAction(view, _onBody(rect), "Rotate CW")
    assert rect.rotation() == other.rotation() == 90.0
    assert (rect.pos(), other.pos()) != before, "group rotation moves the items"
    scene.clearSelection()
