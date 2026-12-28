"""Mouse gestures in a diagram, as a user makes them (review December #55, #56, #60)."""

from __future__ import annotations

from PyQt6.QtCore    import Qt, QPoint, QPointF, QSizeF, QTimer
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest    import QTest

from ConnectEd.scripting import Window

from ConnectEd.core.types import LineHandleId, RectHandleId

from ConnectEd.widgets.menu import Menu

from ConnectEd.widgets.graphics.items.line      import LineItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem

from ConnectEd.widgets.graphics.views.diagram   import DiagramView

from ConnectEd.widgets.graphics.views.diagram.interaction.move import MoveInteraction

from .context_menu import _newDiagramView


def validateMouse(window : Window) -> None:
    """Leaves a modified diagram open (validateUnsavedClose discards it)."""
    doc, view = _newDiagramView(window)
    scene    = doc._object
    viewport = view.viewport()
    assert viewport is not None
    lower, _upper = rects = [
        RectangleItem(QPointF(x, 300), QSizeF(200, 200)) for x in (300, 340)
    ]
    scene.addItems(rects, undoable=True)
    scene.clearSelection()
    QApplication.processEvents()
    both = view.mapFromScene(QPointF(370, 340))  # on both, clear of their grips
    left = Qt.MouseButton.LeftButton

    # Alt+click offers a choice: pick the one underneath, or press Esc.
    shown : list[int] = []
    def answer(*keys : Qt.Key) -> None:
        menu = QApplication.activePopupWidget()
        assert isinstance(menu, Menu), "Alt+click showed no menu"
        shown.append(len(menu.actions()))
        try:
            for key in keys:
                QTest.keyClick(menu, key)
        finally:
            if menu.isVisible():
                menu.close()

    down, enter, escape = Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Escape
    alt = Qt.KeyboardModifier.AltModifier
    QTimer.singleShot(200, lambda: answer(down, down, enter))
    QTest.mouseClick(viewport, left, alt, both)
    assert shown == [2], shown
    assert scene.selectedItems() == [lower], "the item chosen is not selected"
    QTimer.singleShot(200, lambda: answer(down, escape))
    QTest.mouseClick(viewport, left, alt, both)
    assert shown == [2, 2]
    assert scene.selectedItems() == [lower], "Esc changed the selection"

    # Select Area, then Esc.
    actions = window.menuBar()._actions
    actions.editSelectArea.trigger()
    QTest.mouseClick(viewport, left, pos=QPoint(20, 20))
    assert view.marquee.rubber_band.isVisible()
    actions.editCancel.trigger()
    assert not view.marquee.rubber_band.isVisible()

    # Zoom Area with no area.
    zoom = view._zoom
    actions.viewZoomArea.trigger()
    QTest.mouseClick(viewport, left, pos=QPoint(20, 20))
    QApplication.processEvents()
    view.state.mouseLeftClick(*view._mouseArgs())  # not a double click
    assert view._zoom == zoom

    _validateLabelDrag(view)
    _validateResize(view)
    _validateLineEnd(window, view)


def _validateLabelDrag(view : DiagramView) -> None:
    """The label of an input port, which is turned by 180 degrees, follows
    the pointer and stays where it is dropped. So does a mirrored one."""
    scene    = view.scene()
    viewport = view.viewport()
    assert scene is not None and viewport is not None
    left = Qt.MouseButton.LeftButton
    for y, rotation, mirror in ((600, 180.0, False), (700, 90.0, True)):
        port = PortItem()
        port.setName("clock")
        port.setPos(QPointF(600, y))
        port.setRotation(rotation)
        port.setMirrorH(mirror)
        scene.addItems([port], undoable=True)
        scene.clearSelection()
        QApplication.processEvents()
        [label] = port.labelItems()
        before = label.scenePos()
        middle = label.sceneBoundingRect().center()
        start  = view.mapFromScene(middle)
        end    = view.mapFromScene(middle + QPointF(100, 60))
        QTest.mousePress(viewport, left, pos=start)
        for step in (1, 2, 3, 4):
            QTest.mouseMove(viewport, start + (end - start) * step / 4)
            QApplication.processEvents()
        drag = view.interaction
        assert isinstance(drag, MoveInteraction), "the drag did not start"
        # it is measured from where the pointer was when the drag began
        moved = view._snap(view.mapToScene(end)) - drag._ipos
        assert moved.manhattanLength() > 100
        error = label.scenePos() - before - moved
        assert error.manhattanLength() < 0.01, f"preview is out by {error}"
        QTest.mouseRelease(viewport, left, pos=end)
        QApplication.processEvents()
        error = label.scenePos() - before - moved
        assert error.manhattanLength() < 0.01, f"drop is out by {error}"


def _validateResize(view : DiagramView) -> None:
    """The corner of a turned rectangle follows the pointer, and the opposite
    corner stays where it is."""
    scene    = view.scene()
    viewport = view.viewport()
    assert scene is not None and viewport is not None
    left = Qt.MouseButton.LeftButton
    rect = RectangleItem(QPointF(800, 500), QSizeF(200, 100))
    rect.setRotation(90.0)
    scene.addItems([rect], undoable=True)
    scene.clearSelection()
    rect.setSelected(True)
    QApplication.processEvents()
    corner = rect.getHandle(RectHandleId.BOTTOM_RIGHT)
    fixed  = rect.getHandle(RectHandleId.TOP_LEFT).scenePos()
    start  = view.mapFromScene(corner.scenePos())
    end    = view.mapFromScene(corner.scenePos() + QPointF(-60, 100))
    QTest.mousePress(viewport, left, pos=start)
    for step in (1, 2, 3, 4):
        QTest.mouseMove(viewport, start + (end - start) * step / 4)
        QApplication.processEvents()
    target = view._snap(view.mapToScene(end))
    for when in ("preview", "drop"):
        if when == "drop":
            QTest.mouseRelease(viewport, left, pos=end)
            QApplication.processEvents()
        error = corner.scenePos() - target
        assert error.manhattanLength() < 0.01, f"{when} is out by {error}"
        error = rect.getHandle(RectHandleId.TOP_LEFT).scenePos() - fixed
        assert error.manhattanLength() < 0.01, f"{when} moved the far corner {error}"


def _validateLineEnd(window : Window, view : DiagramView) -> None:
    """Rotate CW turns a line, and then its end follows the pointer."""
    scene    = view.scene()
    viewport = view.viewport()
    assert scene is not None and viewport is not None
    left = Qt.MouseButton.LeftButton
    line = LineItem(QPointF(1000, 200), QPointF(1100, 200))
    scene.addItems([line], undoable=True)
    scene.clearSelection()
    line.setSelected(True)
    window.menuBar()._actions.editRotateCW.trigger()
    QApplication.processEvents()
    end = line.getHandle(LineHandleId.P2)
    assert end.scenePos() == QPointF(1000, 300), "the line did not turn"
    start  = view.mapFromScene(end.scenePos())
    finish = view.mapFromScene(end.scenePos() + QPointF(60, 100))
    QTest.mousePress(viewport, left, pos=start)
    for step in (1, 2, 3, 4):
        QTest.mouseMove(viewport, start + (finish - start) * step / 4)
        QApplication.processEvents()
    QTest.mouseRelease(viewport, left, pos=finish)
    QApplication.processEvents()
    error = end.scenePos() - view._snap(view.mapToScene(finish))
    assert error.manhattanLength() < 0.01, f"the end is out by {error}"
    error = line.scenePos() - QPointF(1000, 200)
    assert error.manhattanLength() < 0.01, f"the other end moved {error}"
