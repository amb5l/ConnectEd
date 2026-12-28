from __future__ import annotations

from typing import Self

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QGraphicsItem

from ...items.role   import ChromeItem
from ...items.symbol import SymbolDefinitionItem

from ...items.mixin.clone import ItemCloneMixin

from .host         import asDiagramScene


class DiagramScenePrivateMixin:

    def _topItems(
        self  : Self,
        items : QGraphicsItem | list[QGraphicsItem]
    ) -> list[QGraphicsItem]:
        if not isinstance(items, list):
            items = [items]
        host = asDiagramScene(self)
        # in order, as Qt lists items in none, so that copies stack alike
        return host.inOrder([
            item for item in items
            if not isinstance(item, ChromeItem) and item.parentItem() is None
        ])

    def _selectedTopItems(self : Self) -> list[QGraphicsItem]:
        """Returns selected items that are Items, and are not children."""
        return self._topItems(self._selectedItems())

    def _selectedItems(self : Self) -> list[QGraphicsItem]:
        """Returns selected items that are Items (includes children)."""
        host = asDiagramScene(self)
        return [
            item for item in host.selectedItems()
            if not isinstance(item, ChromeItem)
        ]

    def _clipboardItems(self : Self) -> list[QGraphicsItem]:
        """The selected items that Cut and Copy take. The outline in the symbol
        editor is left out: a symbol has only one, and must keep it."""
        return [
            item for item in self._selectedTopItems()
            if not isinstance(item, SymbolDefinitionItem)
        ]

    def _duplicableItems(
        self  : Self,
        items : list[QGraphicsItem]
    ) -> list[QGraphicsItem]:
        """The items that can be duplicated. An item's parts, such as its
        labels, are left out: they are copied with it. So is the outline in
        the symbol editor, as a symbol has only one."""
        return [
            item for item in self._topItems(items)
            if isinstance(item, ItemCloneMixin)
            and not isinstance(item, SymbolDefinitionItem)
        ]

    def _snap(self : Self, pos : QPointF, snap : QPointF) -> QPointF:
        return QPointF(
                round(pos.x() / snap.x()) * snap.x(),
                round(pos.y() / snap.y()) * snap.y()
            )
