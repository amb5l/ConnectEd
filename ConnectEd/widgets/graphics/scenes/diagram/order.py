from __future__ import annotations

import weakref

from typing            import Self, TypeVar
from typing_extensions import override

from PyQt6.QtWidgets import QGraphicsItem, QGraphicsScene

from .host import asDiagramScene


TItem = TypeVar("TItem", bound=QGraphicsItem)


class DiagramSceneOrderMixin:
    """The order in which items were first added to the scene.

    It is also their stacking order: where items overlap, the later one is in
    front, unless they are of kinds that are always in front or behind. Qt puts
    an item that is added again in front of everything, and does not list items
    in any useful order, so the scene keeps its own record. Files are written in
    this order, and undoing a delete puts an item back at its old depth.
    """

    # instance attributes
    _place_by_item : weakref.WeakKeyDictionary[QGraphicsItem, int]
    _item_by_place : weakref.WeakValueDictionary[int, QGraphicsItem]
    _next_place    : int

    def initOrder(self : Self) -> None:
        # weak, so as not to keep items that only previewed something
        self._place_by_item = weakref.WeakKeyDictionary()
        self._item_by_place = weakref.WeakValueDictionary()
        self._next_place    = 0

    @override
    def addItem(self : Self, item : QGraphicsItem | None) -> None:
        if not isinstance(self, QGraphicsScene):
            raise TypeError("Bad host")
        QGraphicsScene.addItem(self, item)
        if item is None or item.parentItem() is not None:
            return
        if item not in self._place_by_item:
            self._place_by_item[item] = self._next_place
            self._item_by_place[self._next_place] = item
            self._next_place += 1
        elif (above := self._itemAbove(item)) is not None:
            item.stackBefore(above)

    def _itemAbove(self : Self, item : QGraphicsItem) -> QGraphicsItem | None:
        """The next item in the order that is in the scene now."""
        host = asDiagramScene(self)
        for place in range(self._place_by_item[item] + 1, self._next_place):
            above = self._item_by_place.get(place)
            if above is not None and above.scene() is host \
            and above.parentItem() is None:
                return above
        return None

    def inOrder(self : Self, items : list[TItem]) -> list[TItem]:
        """Top level items, in the order in which they were first added."""
        return sorted(
            items,
            key=lambda item : self._place_by_item.get(item, self._next_place)
        )
