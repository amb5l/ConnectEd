"""Mouse gestures in a diagram, as a user makes them (review December #60)."""

from __future__ import annotations

from PyQt6.QtCore    import Qt, QPoint, QPointF, QSizeF, QTimer
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest    import QTest

from ConnectEd.scripting import Window

from ConnectEd.widgets.menu import Menu

from ConnectEd.widgets.graphics.items.rectangle import RectangleItem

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
