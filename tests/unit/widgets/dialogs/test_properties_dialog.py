"""The Properties dialog opens for one item type and for several."""

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QPointF, QSizeF

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.dialogs.properties import PropertiesDialog

from ConnectEd.widgets.dialogs.properties.editor import PropertiesEditorWidget
from ConnectEd.widgets.dialogs.properties.grid   import PropertiesGridWidget

from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene


@pytest.fixture
def scene(connect_ed_app : ConnectEdApp) -> Iterator[DiagramScene]:
    scene = DiagramScene(fresh=False)
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()


def _checkEditor(dialog : PropertiesDialog) -> None:
    """The editor starts on the grid view, with Transpose available."""
    editor = dialog._main_widget
    assert isinstance(editor, PropertiesEditorWidget)
    assert isinstance(editor._main_widget, PropertiesGridWidget)
    assert editor._view_combo.count() == 2
    assert editor._view_combo.currentData() is editor._grid_widget
    assert editor._transpose_checkbox.isEnabled()
    # showing the editor builds the grid from the store
    dialog.show()
    try:
        model = editor._grid_widget.model()
        assert model is not None and model.rowCount() > 0
    finally:
        dialog.hide()


def test_diagram_properties_opens(scene : DiagramScene) -> None:
    dialog = PropertiesDialog([scene])
    _checkEditor(dialog)
    assert dialog.getEdits() == []


def test_item_properties_opens(scene : DiagramScene) -> None:
    rect = RectangleItem(QPointF(0, 0), QSizeF(40, 40))
    scene.addItems([rect])
    dialog = PropertiesDialog([rect])
    _checkEditor(dialog)
    assert dialog.getEdits() == []
