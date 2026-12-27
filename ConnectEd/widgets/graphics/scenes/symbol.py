from __future__ import annotations

import weakref

from typing            import Self
from typing_extensions import override

from PyQt6.QtCore    import QRectF
from PyQt6.QtWidgets import QGraphicsItem
from PyQt6.QtGui     import QPainter

from ....app                           import settings

from ....core.check                    import checked

from ....widgets.graphics.items.symbol import \
    SymbolDefinitionItem, SymbolInstanceItem, isDecoration

from ..items.mixin.clone               import ItemCloneMixin

from .diagram                          import DiagramScene


class SymbolScene(DiagramScene):
    """Scene for editing a single symbol definition."""

    # instance attributes
    _definition : SymbolDefinitionItem | None
    _instance   : weakref.ref[SymbolInstanceItem] | None

    @checked
    def __init__(
        self       : Self,
        definition : SymbolDefinitionItem | None = None,
        instance   : SymbolInstanceItem   | None = None,
    ) -> None:
        super().__init__()
        self._definition = None
        self._instance = None
        self.setSymbol(definition)
        self.setInstance(instance)

    @classmethod
    def forEditing(cls : type[Self], definition : SymbolDefinitionItem) -> Self:
        """A scene on a copy of the definition, for the symbol editor.

        The graphics inside the symbol (its decorations) are lifted out of
        the copy and put beside it, where they can be selected, moved and
        deleted like anything else that is drawn there. ``editedSymbol``
        gathers them back in.
        """
        copy   = definition.clone()
        lifted = copy.decorations()
        for item in lifted:
            item.setParentItem(None)
        scene = cls(copy)
        for item in lifted:
            scene.addItem(item)
        return scene

    def _addOrder(self : Self) -> dict[QGraphicsItem, int]:
        """When each item was first added to the scene, counting from 0."""
        # made on first use: items are added while the scene is being built
        order : dict[QGraphicsItem, int] = self.__dict__.setdefault("_add_order", {})
        return order

    @override
    def addItem(self : Self, item : QGraphicsItem | None) -> None:
        if item is not None:
            order = self._addOrder()
            # an item that comes back (undo of a delete) keeps its place
            order.setdefault(item, len(order))
        super().addItem(item)

    @checked
    def symbol(self : Self) -> SymbolDefinitionItem | None:
        return self._definition

    @checked
    def renameSymbol(self : Self, name : str) -> None:
        """Follow a rename made outside the editor, which a commit would
        otherwise take back."""
        if self._definition is not None:
            self._definition.setName(name)

    @checked
    def editedSymbol(self : Self) -> SymbolDefinitionItem:
        """A copy of the symbol as edited, with the graphics drawn beside it
        gathered inside it, placed relative to it."""
        definition = self._definition
        if definition is None:
            raise RuntimeError("Scene has no symbol")
        copy   = definition.clone()
        origin = definition.scenePos()
        beside = [
            item for item in self.items()
            if item is not definition and item.parentItem() is None
            and isDecoration(item)
        ]
        # In the order they were first added, so that a symbol that is not
        # changed is saved as it was. The scene does not keep that order.
        order = self._addOrder()
        beside.sort(key = lambda item : order.get(item, len(order)))
        for item in beside:
            if not isinstance(item, ItemCloneMixin):
                continue
            inside = item.clone()
            inside.setParentItem(copy)
            inside.moveBy(-origin.x(), -origin.y())
        return copy

    @checked
    def setSymbol(
        self       : Self,
        definition : SymbolDefinitionItem | None,
    ) -> None:
        self._definition = definition
        self.clear()
        if definition is not None:
            self.addItem(definition)

    @checked
    def instance(self : Self) -> SymbolInstanceItem | None:
        if self._instance is None:
            return None
        return self._instance()

    @checked
    def setInstance(
        self     : Self,
        instance : SymbolInstanceItem | None,
    ) -> None:
        self._instance = None if instance is None else weakref.ref(instance)

    @override
    def drawBackground(
        self    : Self,
        painter : QPainter | None,
        rect    : QRectF   | None
    ) -> None:
        if painter is None or rect is None:
            return
        # background
        painter.fillRect(rect, settings().get("theme/background"))
