"""Pins that sit on the outline of a block or of a symbol."""

from __future__ import annotations

from PyQt6.QtWidgets import QGraphicsItem

from .block      import BlockItem
from .block_pin  import BlockPinItem
from .symbol     import SymbolDefinitionItem
from .symbol_pin import SymbolPinItem


EdgePinItem       = BlockPinItem | SymbolPinItem
EdgePinParentItem = BlockItem    | SymbolDefinitionItem


def edgePinParent(item : QGraphicsItem | None) -> EdgePinParentItem | None:
    """The block, or the symbol being edited, whose outline a pin can be moved
    round and which it can be deleted from. None if the item is not such a pin:
    a symbol placed on a diagram takes its pins from its definition."""
    if not isinstance(item, EdgePinItem):
        return None
    parent = item.parentItem()
    if isinstance(item, BlockPinItem):
        return parent if isinstance(parent, BlockItem) else None
    return parent if isinstance(parent, SymbolDefinitionItem) else None
