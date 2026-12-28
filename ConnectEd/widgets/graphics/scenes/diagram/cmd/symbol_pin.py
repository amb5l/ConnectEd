from typing import Self

from ......core.check import checked

from ....items.symbol     import SymbolDefinitionItem
from ....items.symbol_pin import SymbolPinItem

from ..cmd import CmdBase

from .block_pin import dropPin


class CmdAddSymbolPin(CmdBase):
    """Command to add a pin to a symbol definition."""

    # instance attributes
    _parent : SymbolDefinitionItem
    _pin    : SymbolPinItem

    @checked
    def __init__(
        self   : Self,
        parent : SymbolDefinitionItem,
        pin    : SymbolPinItem
    ) -> None:
        super().__init__()
        self._parent = parent
        self._pin = pin

    @checked
    def redo(self : Self) -> None:
        self._pin.setParentItem(self._parent)

    @checked
    def undo(self : Self) -> None:
        dropPin(self._pin)
