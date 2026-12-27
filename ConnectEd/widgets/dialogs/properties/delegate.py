from __future__ import annotations

from typing            import Self, Any, Protocol, runtime_checkable
from typing_extensions import override

from PyQt6.QtCore    import Qt, QEvent, QRect, QSize, QModelIndex, \
                            QAbstractItemModel, pyqtSignal
from PyQt6.QtWidgets import QWidget, QLineEdit, QApplication, QStyle, \
                            QStyledItemDelegate, QStyleOptionViewItem
from PyQt6.QtGui     import QPainter, QMouseEvent, QStandardItemModel

from ....core.check import checked
from ....core.types import DataKind

from ...utils       import kind2dialogEditor

from ...table.item  import TableItem
from ...table.model import TableProxy

from .item import PropertiesValueItem


@runtime_checkable
class _ValueEditor(Protocol):
    def value(self) -> Any: ...


class PropertiesDelegate(QStyledItemDelegate):
    """Edits a property's value with the editor for its kind."""

    @checked
    def __init__(self : Self, parent : QWidget | None = None) -> None:
        super().__init__(parent)

    @override
    def createEditor(
        self   : Self,
        parent : QWidget | None,
        option : QStyleOptionViewItem,
        index  : QModelIndex
    ) -> QWidget | None:
        if (item := self._item(index)) is None or not item.isEditable():
            return None
        kind = item.kind()
        # a true or false value is changed with the check box in its cell
        if kind is None or kind in (DataKind.DUMMY, DataKind.BOOL):
            return None
        # a block pin that is not on a block has no Edge or Offset to change
        if not isinstance(item.value(), (*kind.types(), int)):
            return None
        editor = kind2dialogEditor(kind)(value=item.value(), parent=parent)
        # the cell's own text would show through a line editor
        editor.setAutoFillBackground(True)
        return editor

    @override
    def setEditorData(
        self   : Self,
        editor : QWidget | None,
        index  : QModelIndex
    ) -> None:
        """The editor is made with its value, which it compares with."""

    @override
    def setModelData(
        self   : Self,
        editor : QWidget            | None,
        model  : QAbstractItemModel | None,
        index  : QModelIndex
    ) -> None:
        if not isinstance(editor, _ValueEditor):
            return
        if isinstance(editor, QLineEdit) and not editor.hasAcceptableInput():
            return
        if (item := self._item(index)) is None:
            return
        value = editor.value()  # NO_CHANGE if it is as it was
        # None is the default for a colour, say, but a mistake for a number
        if isinstance(value, item.types()):
            item.setValue(value)

    def _item(self : Self, index : QModelIndex) -> PropertiesValueItem | None:
        """The item at an index of the table, which may be transposed."""
        model = index.model()
        if isinstance(model, TableProxy):
            index = model.mapToSource(index)
            model = index.model()
        if not isinstance(model, QStandardItemModel):
            return None
        item = model.itemFromIndex(index)
        return item if isinstance(item, PropertiesValueItem) else None


class ExpanderDelegate(QStyledItemDelegate):
    """
    Paints a tree branch in a dedicated gutter column.

    Cell value (TableItem.value / UserRole+current):
      True  — has extra children, expanded
      False — has extra children, collapsed
      None  — no extra children (blank)
    """

    toggled = pyqtSignal(QModelIndex, bool)

    @checked
    def __init__(self : Self, parent : QWidget | None = None) -> None:
        super().__init__(parent)

    def paint(
        self    : Self,
        painter : QPainter | None,
        option  : QStyleOptionViewItem,
        index   : QModelIndex
    ) -> None:
        super().paint(painter, option, index)
        if painter is None:
            return
        expanded = self._expanded(index)
        if expanded is None:
            return
        widget = option.widget
        style = widget.style() if widget is not None else QApplication.style()
        branch = QStyleOptionViewItem(option)
        branch.rect = self._indicatorRect(option, widget)
        branch.state |= QStyle.StateFlag.State_Children
        if expanded:
            branch.state |= QStyle.StateFlag.State_Open
        if style is None:
            return
        style.drawPrimitive(
            QStyle.PrimitiveElement.PE_IndicatorBranch,
            branch,
            painter,
            widget
        )

    def createEditor(
        self   : Self,
        parent : QWidget | None,
        option : QStyleOptionViewItem,
        index  : QModelIndex
    ) -> QWidget | None:
        return None

    def editorEvent(
        self   : Self,
        event  : QEvent             | None,
        model  : QAbstractItemModel | None,
        option : QStyleOptionViewItem,
        index  : QModelIndex
    ) -> bool:
        if event is None or model is None:
            return False
        expanded = self._expanded(index)
        if expanded is None:
            return False
        if event.type() != QEvent.Type.MouseButtonRelease:
            return False
        if not isinstance(event, QMouseEvent):
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        if not option.rect.contains(event.pos()):
            return False
        if not isinstance(model, QStandardItemModel):
            return False
        item = model.itemFromIndex(index)
        if not isinstance(item, TableItem):
            return False
        item.setValue(not expanded)
        self.toggled.emit(index, not expanded)
        return True

    def sizeHint(
        self   : Self,
        option : QStyleOptionViewItem,
        index  : QModelIndex
    ) -> QSize:
        widget = option.widget
        style = widget.style() if widget is not None else QApplication.style()
        if style is None:
            return QSize(0, 0)
        width = style.pixelMetric(
            QStyle.PixelMetric.PM_IndicatorWidth, option, widget
        )
        height = super().sizeHint(option, index).height()
        return QSize(width + 4, height)

    def _expanded(self : Self, index : QModelIndex) -> bool | None:
        model = index.model()
        if isinstance(model, QStandardItemModel):
            item = model.itemFromIndex(index)
            if isinstance(item, TableItem):
                value = item.value()
                return value if isinstance(value, bool) else None
        value = index.data(Qt.ItemDataRole.UserRole + TableItem._IDX_CURRENT)
        return value if isinstance(value, bool) else None

    def _indicatorRect(
        self   : Self,
        option : QStyleOptionViewItem,
        widget : QWidget | None
    ) -> QRect:
        style = widget.style() if widget is not None else QApplication.style()
        if style is None:
            return QRect(0, 0, 0, 0)
        size = style.pixelMetric(
            QStyle.PixelMetric.PM_IndicatorWidth, option, widget
        )
        cell = option.rect
        return QRect(
            cell.x() + (cell.width()  - size) // 2,
            cell.y() + (cell.height() - size) // 2,
            size,
            size
        )
