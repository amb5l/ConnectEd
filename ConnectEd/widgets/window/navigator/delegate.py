from typing import Self

from PyQt6.QtCore    import Qt, QAbstractItemModel, QModelIndex
from PyQt6.QtWidgets import QStyledItemDelegate, QWidget, QLineEdit

from ....app        import window

from ....core.doc   import DocBinding
from ....core.utils import cleanText

from .types         import NavItem, NavModel


class NavItemDelegate(QStyledItemDelegate):
    """Commit inline tree edits through ``Doc.navSetLabel``."""

    def setEditorData(
        self   : Self,
        editor : QWidget | None,
        index  : QModelIndex,
    ) -> None:
        """Edit the name alone: the row may show an asterisk after it."""
        binding = index.data(Qt.ItemDataRole.UserRole)
        if isinstance(binding, DocBinding) and isinstance(editor, QLineEdit) \
        and not isinstance(binding.subject, str):
            editor.setText(binding.doc.navLabel(binding.subject))
            return
        super().setEditorData(editor, index)

    def setModelData(
        self   : Self,
        editor : QWidget            | None,
        model  : QAbstractItemModel | None,
        index  : QModelIndex,
    ) -> None:
        if not isinstance(model, NavModel):
            super().setModelData(editor, model, index)
            return
        if not isinstance(item := model.itemFromIndex(index), NavItem):
            super().setModelData(editor, model, index)
            return
        binding : DocBinding | None = item.data(Qt.ItemDataRole.UserRole)
        if binding is None or isinstance(binding.subject, str):
            super().setModelData(editor, model, index)
            return
        if not isinstance(editor, QLineEdit):
            super().setModelData(editor, model, index)
            return
        # the document updates the row, with its asterisk
        if binding.doc.navSetLabel(binding.subject, cleanText(editor.text())):
            window().mdiArea().onSubWindowsChanged()  # their titles
