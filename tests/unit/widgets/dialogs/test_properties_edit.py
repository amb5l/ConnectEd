"""Every kind of value can be changed in the Properties dialog
(review December #47)."""

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from typing          import Any
from collections.abc import Callable, Iterator

from PyQt6.QtCore    import Qt, QModelIndex, QPoint, QPointF, QTimer
from PyQt6.QtWidgets import QApplication, QComboBox, QLineEdit, QMessageBox, \
                            QTextEdit, QWidget, QStyle, QStyleOptionViewItem
from PyQt6.QtGui     import QColor, QFontDatabase
from PyQt6.QtTest    import QTest

from ConnectEd.app        import ConnectEdApp
from ConnectEd.core.types import DataKind, Edge, EdgeLoc, RectHandleId

from ConnectEd.widgets.dialogs.color       import ColorDialog
from ConnectEd.widgets.dialogs.properties  import PropertiesDialog
from ConnectEd.widgets.graphics.properties import PropertiesMixin

from ConnectEd.widgets.dialogs.properties.grid import PropertiesGridWidget
from ConnectEd.widgets.dialogs.properties.item import PropertiesValueItem

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.ellipse   import EllipseItem
from ConnectEd.widgets.graphics.items.gate      import AndGateItem, BufGateItem
from ConnectEd.widgets.graphics.items.line      import LineItem
from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.polyline  import PolylineItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.items.tap       import TapItem
from ConnectEd.widgets.graphics.items.text      import TextItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene


@pytest.fixture
def scene(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    monkeypatch    : pytest.MonkeyPatch,
) -> Iterator[DiagramScene]:
    # there may be no fonts when the tests run without a display
    monkeypatch.setattr(QFontDatabase, "families", lambda: ["Arial", "Courier New"])
    scene = DiagramScene(fresh=False)
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()
    assert qt_exceptions == []


class _Dialog:
    """The dialog open on one owner, used as its user would."""

    def __init__(self, owner : PropertiesMixin, transposed : bool = False) -> None:
        self.dialog = PropertiesDialog([owner])
        self.dialog.show()
        grid = self.dialog._main_widget._grid_widget  # type: ignore[union-attr]
        assert isinstance(grid, PropertiesGridWidget)
        self.grid = grid
        grid.setTransposed(transposed)

    def index(self, name : str) -> QModelIndex:
        source = self.grid._model
        column = next(
            c for c in range(source.columnCount())
            if source.headerData(c, Qt.Orientation.Horizontal) == name
        )
        index = source.index(0, column)
        return self.grid._proxy.mapFromSource(index) if self.grid.transposed() \
            else index

    def item(self, name : str) -> PropertiesValueItem:
        source = self.grid._model
        index  = self.index(name)
        if self.grid.transposed():
            index = self.grid._proxy.mapToSource(index)
        item = source.itemFromIndex(index)
        assert isinstance(item, PropertiesValueItem)
        return item

    def editor(self, name : str) -> QWidget:
        """Open the cell's editor, as a double click does."""
        index = self.index(name)
        self.grid.scrollTo(index)
        self.grid.edit(index)
        editor = self.grid.indexWidget(index)
        assert editor is not None, f"{name} has no editor"
        return editor

    def close(self, editor : QWidget) -> None:
        self.grid.commitData(editor)
        self.grid.closeEditor(editor, self.grid.itemDelegate().EndEditHint.NoHint)  # type: ignore[union-attr]

    def click(self, name : str) -> None:
        """Click a cell's check box."""
        index = self.index(name)
        self.grid.scrollTo(index)
        option = QStyleOptionViewItem()
        option.initFrom(self.grid)
        option.rect = self.grid.visualRect(index)
        option.features |= QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
        style = self.grid.style()
        assert style is not None
        box = style.subElementRect(
            QStyle.SubElement.SE_ItemViewItemCheckIndicator, option, self.grid
        )
        QTest.mouseClick(
            self.grid.viewport(), Qt.MouseButton.LeftButton, pos=box.center()
        )

    def change(self, name : str) -> Any:
        """Change a value to another, and return it."""
        item = self.item(name)
        if item.kind() is DataKind.BOOL:
            self.click(name)
            return item.value()
        editor = self.editor(name)
        if isinstance(editor, QComboBox):
            # the last entry is a real value, not <default> or <custom>
            last = editor.count() - 1
            editor.setCurrentIndex(last - 1 if editor.currentIndex() == last else last)
            value = editor.currentData()
        elif isinstance(editor, QTextEdit):
            editor.setPlainText(value := "two\nlines")
        else:
            assert isinstance(editor, QLineEdit)
            match item.kind():
                case DataKind.FLOAT | DataKind.SIZE:
                    value = 42.5
                case DataKind.STR:
                    value = "HHH" if name == "Inputs" else "L" if name in (
                        "Input", "Output"
                    ) else "new"
                case kind:
                    pytest.fail(f"{name}: no new value for {kind}")
            editor.setText(str(value))
        self.close(editor)
        return value


def _pin(scene : DiagramScene) -> BlockPinItem:
    block = BlockItem(QPointF(0, 0), QPointF(100, 100))
    scene.addItems([block])
    pin = scene.addBlockPin(block, BlockPinItem())
    pin.setLoc(EdgeLoc(Edge.LEFT, 50.0))
    return pin


def _add(item : Any) -> Callable[[DiagramScene], PropertiesMixin]:
    def add(scene : DiagramScene) -> PropertiesMixin:
        made = item()
        scene.addItems([made])
        return made
    return add


_OWNERS : dict[str, Callable[[DiagramScene], PropertiesMixin]] = {
    "diagram"   : lambda scene: scene,
    "pin"       : _pin,
    "block"     : _add(lambda: BlockItem(QPointF(0, 0), QPointF(100, 100))),
    "gate"      : _add(lambda: AndGateItem(2)),
    "buffer"    : _add(BufGateItem),
    "port"      : _add(PortItem),
    "tap"       : _add(TapItem),
    "label"     : _add(lambda: NetLabelItem(name="Name", value="data")),
    "text"      : _add(TextItem),
    "line"      : _add(lambda: LineItem(QPointF(0, 0), QPointF(50, 50))),
    "rectangle" : _add(lambda: RectangleItem(QPointF(0, 0), QPointF(60, 60))),
    "ellipse"   : _add(lambda: EllipseItem(QPointF(0, 0), QPointF(60, 60))),
    "polyline"  : _add(lambda: PolylineItem(
        QPointF(0, 0), [QPointF(50, 0), QPointF(50, 50)]
    )),
}


@pytest.mark.parametrize("make", _OWNERS.values(), ids=_OWNERS.keys())
def test_every_property_can_be_changed(
    scene : DiagramScene, make : Callable[[DiagramScene], PropertiesMixin]
) -> None:
    owner = make(scene)
    names = [n for n, p in owner.properties.items() if p.writeable()]
    assert names
    for name in names:
        before = owner.properties[name].value(raw=True)
        dialog = _Dialog(owner)
        value  = dialog.change(name)
        edits  = dialog.dialog.getEdits()
        dialog.dialog.close()
        assert value != before, name
        assert len(edits) == 1, name
        index = scene.undo_stack.index()
        scene.editProperties(edits, undoable=True)
        assert owner.properties[name].value(raw=True) == value, name
        assert scene.undo_stack.index() == index + 1, name
        scene.undo_stack.undo()
        assert owner.properties[name].value(raw=True) == before, name


@pytest.fixture
def text(scene : DiagramScene) -> TextItem:
    item = TextItem()
    scene.addItems([item])
    return item


@pytest.mark.parametrize("make", _OWNERS.values(), ids=_OWNERS.keys())
def test_opening_an_editor_changes_nothing(
    scene : DiagramScene, make : Callable[[DiagramScene], PropertiesMixin]
) -> None:
    owner  = make(scene)
    dialog = _Dialog(owner)
    for name, prop in owner.properties.items():
        if prop.writeable() and prop.kind() is not DataKind.BOOL:
            dialog.close(dialog.editor(name))
    assert dialog.dialog.getEdits() == []


@pytest.mark.parametrize("name", ["X", "MirrorH", "Text Color", "Origin"])
def test_change_in_the_transposed_table(text : TextItem, name : str) -> None:
    dialog = _Dialog(text, transposed=True)
    value  = dialog.change(name)
    edit,  = dialog.dialog.getEdits()
    assert edit.edit.value == value  # type: ignore[union-attr]


def test_mirror_check_box_goes_on_and_off(text : TextItem) -> None:
    dialog = _Dialog(text)
    dialog.click("MirrorV")
    assert dialog.item("MirrorV").value() is True
    dialog.click("MirrorV")
    assert dialog.item("MirrorV").value() is False
    assert dialog.dialog.getEdits() == []


def test_editor_opened_again_has_the_new_value(text : TextItem) -> None:
    dialog = _Dialog(text)
    dialog.change("X")
    editor = dialog.editor("X")
    assert isinstance(editor, QLineEdit) and editor.text() == "42.5"
    dialog.close(editor)
    assert dialog.item("X").value() == 42.5


def test_back_to_the_default(text : TextItem) -> None:
    text.setTextColor(QColor("#123456"))
    text.setTextBold(True)
    dialog = _Dialog(text)
    assert dialog.item("Text Bold").text() == "On"
    for name in ("Text Color", "Text Bold"):
        editor = dialog.editor(name)
        assert isinstance(editor, QComboBox)
        editor.setCurrentIndex(editor.findText("<default", Qt.MatchFlag.MatchStartsWith))
        dialog.close(editor)
        assert dialog.item(name).value() is None
    text.scene().editProperties(dialog.dialog.getEdits())  # type: ignore[union-attr]
    assert text.textColor() is None and text.textBold() is None


@pytest.mark.parametrize("typed", ["", "-", "1e"])
def test_not_a_number_is_ignored(text : TextItem, typed : str) -> None:
    dialog = _Dialog(text)
    editor = dialog.editor("X")
    assert isinstance(editor, QLineEdit)
    editor.setText(typed)
    dialog.close(editor)
    assert dialog.dialog.getEdits() == []


def test_pin_off_a_block_has_no_edge_to_change(scene : DiagramScene) -> None:
    dialog = _Dialog(BlockPinItem())
    index  = dialog.index("Edge")
    dialog.grid.edit(index)
    assert dialog.grid.indexWidget(index) is None


def test_origin_is_the_one_chosen(scene : DiagramScene) -> None:
    rect = RectangleItem(QPointF(0, 0), QPointF(60, 60))
    scene.addItems([rect])
    dialog = _Dialog(rect)
    editor = dialog.editor("Origin")
    assert isinstance(editor, QComboBox)
    editor.setCurrentIndex(editor.findData(RectHandleId.TOP_RIGHT))
    dialog.close(editor)
    scene.editProperties(dialog.dialog.getEdits())
    assert rect.origin() is RectHandleId.TOP_RIGHT


def test_ok_takes_the_value_being_typed(text : TextItem) -> None:
    dialog = _Dialog(text)
    dialog.dialog.activateWindow()
    QApplication.processEvents()
    editor = dialog.editor("X")
    editor.setFocus()
    assert isinstance(editor, QLineEdit)
    editor.selectAll()
    QTest.keyClicks(editor, "77")
    ok = next(
        b for b in dialog.dialog.findChildren(QWidget)
        if getattr(b, "text", lambda: "")() == "OK"
    )
    QTest.mouseClick(ok, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    edit, = dialog.dialog.getEdits()
    assert edit.edit.value == 77.0  # type: ignore[union-attr]


def test_value_the_item_does_not_use_is_read_only(scene : DiagramScene) -> None:
    """A gate has no line width of its own, so changing it would do nothing."""
    gate = AndGateItem(2)
    scene.addItems([gate])
    assert not gate.properties["Line Width"].writeable()
    assert not _Dialog(gate).item("Line Width").isEditable()


def test_custom_property(text : TextItem) -> None:
    text.propertyAdd("Vendor", DataKind.STR, "old")
    dialog = _Dialog(text)
    dialog.change("Vendor")
    text.scene().editProperties(dialog.dialog.getEdits())  # type: ignore[union-attr]
    assert text.properties["Vendor"].value() == "new"


def test_custom_color(text : TextItem) -> None:
    """The cell's editor stays while its own dialog is open."""
    dialog = _Dialog(text)
    dialog.dialog.activateWindow()
    QApplication.processEvents()
    editor = dialog.editor("Text Color")
    assert isinstance(editor, QComboBox)
    editor.setFocus()
    chosen : list[bool] = []

    def choose() -> None:
        color = QApplication.activeModalWidget()
        assert isinstance(color, ColorDialog)
        color.setCurrentColor(QColor("#123456"))
        color.accept()
        chosen.append(True)

    QTimer.singleShot(200, choose)
    index = editor.findText("<custom", Qt.MatchFlag.MatchStartsWith)
    editor.setCurrentIndex(index)
    editor.activated.emit(index)  # returns when the color dialog closes
    assert chosen
    dialog.close(editor)
    assert dialog.item("Text Color").value() == QColor("#123456")


def test_bad_gate_inputs_keep_the_dialog_open(
    scene : DiagramScene, monkeypatch : pytest.MonkeyPatch
) -> None:
    said : list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: said.append(args[2]))
    gate = AndGateItem(2)
    scene.addItems([gate])
    dialog = _Dialog(gate)
    editor = dialog.editor("Inputs")
    assert isinstance(editor, QLineEdit)
    editor.setText("HX")
    dialog.close(editor)
    dialog.dialog.accept()
    assert dialog.dialog.isVisible()
    assert "H (active high) or L (active low)" in said[0]
