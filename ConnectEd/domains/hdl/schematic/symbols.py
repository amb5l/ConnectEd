from __future__ import annotations

from typing import Self

from ....app import logger

from ....widgets.graphics.items.symbol import SymbolDefinitionItem

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ....widgets.graphics.scenes.symbol import SymbolScene


class SymbolsMixin:
    """Definitions mixin for schematic diagram, design and library."""

    _symbols : dict[str, SymbolDefinitionItem]

    def initSymbols(self : Self) -> None:
        self._symbols = {}

    def getSymbols(self : Self) -> dict[str, SymbolDefinitionItem]:
        return self._symbols

    def getSymbol(self : Self, name: str) -> SymbolDefinitionItem | None:
        return None if name not in self._symbols \
            else self._symbols[name]

    def addSymbol(self : Self, definition: SymbolDefinitionItem) -> None:
        if definition.name() in self._symbols:
            raise ValueError(f"Definition {definition.name()} already exists")
        self._symbols[definition.name()] = definition

    def addSymbols(self : Self, symbols: list[SymbolDefinitionItem]) -> None:
        for symbol in symbols:
            self.addSymbol(symbol)

    def renSymbol(self : Self, symbol: SymbolDefinitionItem, name: str) -> None:
        """Rename a symbol, here and on the symbol itself."""
        old = symbol.name()
        if name == old:
            return
        if name in self._symbols:
            raise ValueError(f"Symbol {name} already exists")
        if self._symbols.get(old) is not symbol:
            raise ValueError(f"Symbol {old} is not one of these")
        # keep its place in the order
        self._symbols = {
            (name if key == old else key) : value
            for key, value in self._symbols.items()
        }
        symbol.setName(name)

    def commitSymbol(self : Self, symbol: SymbolDefinitionItem, scene: SymbolScene) -> None:
        """Take a symbol back from the scene it was edited in.

        A new name is taken too, unless another symbol already has it: then
        the symbol keeps its name, and everything else is still taken.
        """
        edited = scene.editedSymbol()
        symbol.syncFromDefinition(edited)
        name = edited.name()
        if name == symbol.name():
            return
        if name in self._symbols:
            logger().warning(
                f"Symbol {symbol.name()} not renamed: there is already a "
                f"symbol {name}"
            )
            return
        self.renSymbol(symbol, name)

