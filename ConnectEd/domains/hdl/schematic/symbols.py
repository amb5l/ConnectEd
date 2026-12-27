from __future__ import annotations

from typing import Self

from PyQt6.QtWidgets import QGraphicsScene

from ....app import logger

from ....widgets.graphics.items.symbol import SymbolDefinitionItem, \
                                              SymbolInstanceItem

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ....widgets.graphics.items.segment import SegmentItem
    from ....widgets.graphics.scenes.symbol import SymbolScene


def showMessage(text : str) -> None:
    """Tell the user something in the status bar, without stopping them."""
    from ....app import window
    if (status_bar := window().statusBar()) is not None:
        status_bar.showMessage(text, 10000)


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
        """Rename a symbol: here, on the symbol itself, and on its instances
        in a diagram, which find their symbol by its name when loaded."""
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
        if isinstance(self, QGraphicsScene):
            for item in self.items():
                if isinstance(item, SymbolInstanceItem) and item.name() == old:
                    item.setName(name)

    def commitSymbol(
        self   : Self,
        symbol : SymbolDefinitionItem,
        scene  : SymbolScene
    ) -> str | None:
        """Take a symbol back from the scene it was edited in.

        A new name is taken too, unless another symbol already has it. Then
        the symbol keeps its name, in the scene as well, everything else is
        still taken, and the name that was refused is returned for the
        caller to tell the user. Otherwise returns None.
        """
        edited = scene.editedSymbol()
        symbol.syncFromDefinition(edited)
        name    = edited.name()
        refused = None
        if name != symbol.name():
            if name in self._symbols:
                logger().warning(
                    f"Symbol {symbol.name()} not renamed: there is already a "
                    f"symbol {name}"
                )
                if (shown := scene.symbol()) is not None:
                    shown.setName(symbol.name())  # show the name it still has
                refused = name
            else:
                self.renSymbol(symbol, name)
        self.refreshInstances(symbol)
        return refused

    def refreshInstances(self : Self, symbol : SymbolDefinitionItem) -> None:
        """In a diagram, bring the placed instances of a symbol up to date
        with it: outline, pins and graphics.

        A wire stays on its pin if the symbol still has a pin of that name,
        and follows it if it has moved. A wire on a pin that the symbol no
        longer has is left where it is, ending in free space where the pin
        was. This is not an undo step, like the commit it follows.
        """
        if not isinstance(self, QGraphicsScene):
            return
        from ....widgets.graphics.items.node     import fixedNodes
        from ....widgets.graphics.scenes.diagram import DiagramScene
        host = self if isinstance(self, DiagramScene) else None
        for item in self.items():
            if not isinstance(item, SymbolInstanceItem) \
            or not (item.definition() is symbol or item.name() == symbol.name()):
                continue
            links : list[SegmentItem] = []
            if host is not None:
                for pin in item.pinsNotIn(symbol):
                    host.detachSegmentsNode(list(pin.node().segments()), pin.node())
                links = host.links(fixedNodes(item))
            item.syncFromDefinition(symbol)
            if host is not None:
                host.removeBrokenLinks(links)

    def commitSymbolAndTell(
        self   : Self,
        symbol : SymbolDefinitionItem,
        scene  : SymbolScene
    ) -> None:
        """``commitSymbol``, telling the user if the new name was refused."""
        refused = self.commitSymbol(symbol, scene)
        if refused is not None:
            showMessage(
                f"Symbol '{symbol.name()}' was not renamed: there is "
                f"already a symbol '{refused}'"
            )

