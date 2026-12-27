"""Properties dialog: change a number, as a user does."""

from __future__ import annotations

from PyQt6.QtCore    import Qt, QPointF, QSizeF, QTimer
from PyQt6.QtWidgets import QApplication, QLineEdit
from PyQt6.QtTest    import QTest

from ConnectEd.scripting import Window

from ConnectEd.widgets.dialogs.properties import PropertiesDialog

from ConnectEd.widgets.dialogs.properties.editor import PropertiesEditorWidget
from ConnectEd.widgets.graphics.items.rectangle  import RectangleItem

from .context_menu import _newDiagramView


def _edit(done : list[bool]) -> None:
    """Drive the open dialog: double-click X, type a number, press OK."""
    dialog = QApplication.activeModalWidget()
    assert isinstance(dialog, PropertiesDialog)
    try:
        editor = dialog._main_widget
        assert isinstance(editor, PropertiesEditorWidget)
        grid  = editor._grid_widget
        names = [
            grid._model.headerData(c, Qt.Orientation.Horizontal)
            for c in range(grid._model.columnCount())
        ]
        index = grid._model.index(0, names.index("X"))
        grid.scrollTo(index)
        pos = grid.visualRect(index).center()
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        QTest.mouseDClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        cell = grid.indexWidget(index)
        assert isinstance(cell, QLineEdit), "a double click opened no editor"
        cell.selectAll()
        QTest.keyClicks(cell, "250")
        QTest.keyClick(cell, Qt.Key.Key_Return)
        assert dialog.isVisible(), "Return in a cell closed the dialog"
        done.append(True)
        dialog.accept()
    finally:
        if dialog.isVisible():
            dialog.reject()


def validateProperties(window : Window) -> None:
    """Leaves a modified diagram open (validateUnsavedClose discards it)."""
    doc, view = _newDiagramView(window)
    scene = doc._object
    rect  = RectangleItem(QPointF(100, 100), QSizeF(120, 80))
    scene.addItems([rect], undoable=True)
    x     = rect.x()
    steps = scene.undo_stack.count()
    done : list[bool] = []
    QTimer.singleShot(200, lambda: _edit(done))
    view.editItemProperties(rect)  # returns when the dialog closes
    assert done, "the Properties dialog was not driven"
    assert rect.x() == 250.0, f"X is {rect.x()}"
    assert scene.undo_stack.count() == steps + 1
    scene.undo_stack.undo()
    assert rect.x() == x
