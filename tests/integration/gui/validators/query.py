"""Edit > Query with an item selected (review December #58)."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QSizeF

from ConnectEd.scripting import Window

from ConnectEd.widgets.graphics.items.rectangle import RectangleItem

from .context_menu import _newDiagramView


def validateQuery(window : Window) -> None:
    """Leaves a modified diagram open (validateUnsavedClose discards it)."""
    doc, view = _newDiagramView(window)
    rect = RectangleItem(QPointF(100, 100), QSizeF(120, 80))
    doc._object.addItems([rect], undoable=True)
    doc._object.clearSelection()
    rect.setSelected(True)
    window.menuBar()._actions.editQuery.trigger()
    query, = view._query_windows
    try:
        assert query.isVisible(), "Query opened no window"
        row = query._model.item(0)
        assert row is not None and row.text() == "RectangleItem"
        shown = {
            name.text(): value.text()
            for r in range(row.rowCount())
            if (name := row.child(r, 1)) and (value := row.child(r, 2))
        }
        assert shown["Width"] == "120", shown
    finally:
        query.close()
