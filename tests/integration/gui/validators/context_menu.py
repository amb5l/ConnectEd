"""Diagram context menu: item Rotate CW/CCW, and the menus of item grips."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QSizeF
from PyQt6.QtGui  import QContextMenuEvent

from ConnectEd.app       import session
from ConnectEd.scripting import Window

from ConnectEd.core.types import Direction, Edge

from ConnectEd.widgets.menu import Menu

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
from ConnectEd.widgets.graphics.items.base_rect  import RectResizeGripItem
from ConnectEd.widgets.graphics.items.block      import BlockItem
from ConnectEd.widgets.graphics.items.block_pin  import BlockPinItem
from ConnectEd.widgets.graphics.items.grip       import GripItem, MoveGripItem, ResizeGripItem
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

    # a selection of two: they rotate together about the menu's position
    # (validateGroupRotate checks where they end up)
    other = RectangleItem(QPointF(300, 100), QSizeF(120, 80))
    scene.addItems([other], undoable=True)
    rect.setSelected(True)
    other.setSelected(True)
    before = rect.pos(), other.pos()
    _contextMenuAction(view, _onBody(rect), "Rotate CW")
    assert rect.rotation() == other.rotation() == 90.0
    assert (rect.pos(), other.pos()) != before, "group rotation moves the items"
    scene.clearSelection()


def _grip(item : RectangleItem | BlockPinItem, cls : type[GripItem]) -> GripItem:
    """One of the selected item's grips, of exactly this class."""
    scene = item.scene()
    assert scene is not None
    grips = [
        g for g in scene.items()
        if type(g) is cls and isinstance(g, MoveGripItem) and g.item() is item
    ]
    assert grips, f"{type(item).__name__} has no {cls.__name__} (is it selected?)"
    return grips[0]


def _finish(view : DiagramView, spos : QPointF) -> None:
    """Complete the interaction a menu action started, as a click at spos would.

    The interaction may already have moved its preview to the real mouse
    position, so take spos from positions read before the action ran.
    """
    interaction = view.interaction
    assert interaction is not None, "the action did not start an interaction"
    interaction.update(spos)
    assert interaction.commit(spos)
    view.editCancel()  # back to idle


def validateGripMenus(window : Window) -> None:
    """Right-click on a grip: every action runs. Leaves a modified diagram open."""
    doc, view = _newDiagramView(window)
    scene = doc._object
    offset = QPointF(20, 20)

    rect = RectangleItem(QPointF(100, 100), QSizeF(120, 80))
    scene.addItems([rect], undoable=True)
    rect.setSelected(True)

    # resize grip: Resize changes the size
    grip = _grip(rect, RectResizeGripItem)
    size = rect.sceneBoundingRect().size()
    steps = scene.undo_stack.count()
    start = grip.scenePos()
    _contextMenuAction(view, start, "Resize")
    _finish(view, start + offset)
    assert rect.sceneBoundingRect().size() != size, "Resize did not resize"
    assert scene.undo_stack.count() == steps + 1
    scene.undo_stack.undo()

    # move grips, and the moves a resize grip offers: the item moves
    for cls, text in [
        (MoveGripItem,       "Slide"),
        (MoveGripItem,       "Move"),
        (RectResizeGripItem, "Slide"),
        (RectResizeGripItem, "Move"),
    ]:
        grip = _grip(rect, cls)
        pos  = rect.pos()
        size = rect.sceneBoundingRect().size()
        start = grip.scenePos()
        _contextMenuAction(view, start, text)
        _finish(view, start + offset)
        # The menu uses the grip under the cursor, which may be a near
        # neighbour of this one, so check the kind of change, not its size.
        assert rect.pos() != pos, f"{cls.__name__} {text} did not move it"
        assert rect.sceneBoundingRect().size() == size, f"{cls.__name__} {text} resized it"
        scene.undo_stack.undo()
        assert rect.pos() == pos

    # block pin grip: Slide moves the pin along its block's edge
    block = BlockItem(QPointF(300, 300), QPointF(460, 420))
    scene.addItems([block], undoable=True)
    pin = BlockPinItem()
    pin.setName("a")
    pin.setDirection(Direction.IN)
    pin.setLocEdge(Edge.LEFT)
    pin.setLocOffset(40.0)
    scene.addBlockPin(block, pin, undoable=True)
    scene.clearSelection()
    pin.setSelected(True)
    grip = _grip(pin, ResizeGripItem)
    loc = pin.loc()
    start = grip.scenePos()
    _contextMenuAction(view, start, "Slide")
    _finish(view, start + QPointF(0, 20))
    assert pin.loc().edge == Edge.LEFT, "the pin left its edge"
    assert pin.loc() != loc, "Slide did not move the pin"
    scene.clearSelection()


def validateDuplicate(window : Window) -> None:
    """Edit > Duplicate (review December #52). Leaves a modified diagram open."""
    doc, view = _newDiagramView(window)
    scene = doc._object
    action = window.menuBar()._actions.editDuplicate
    assert not action.isEnabled(), "Duplicate is on with nothing selected"
    rect = RectangleItem(QPointF(100, 100), QSizeF(120, 80))
    scene.addItems([rect], undoable=True)
    scene.clearSelection()
    assert not action.isEnabled()
    rect.setSelected(True)
    assert action.isEnabled(), "Duplicate is off with an item selected"
    before = scene.undo_stack.count()
    action.trigger()
    _finish(view, QPointF(400, 400))
    rects = [i for i in scene.items() if isinstance(i, RectangleItem)]
    assert len(rects) == 2, "Duplicate did not make a copy"
    assert scene.undo_stack.count() == before + 1
    scene.clearSelection()
    assert not action.isEnabled()
