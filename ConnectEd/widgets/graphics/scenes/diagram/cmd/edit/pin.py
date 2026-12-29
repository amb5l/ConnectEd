from __future__ import annotations

from typing      import Self
from dataclasses import dataclass

from .......core.check     import checked

from .....items.port_pin   import PortPinMixin, PortPinPathItem
from .....items.symbol_pin import SymbolPinItem

from ..                    import CmdSceneItem

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from .......core.types   import Direction
    from .....scenes.diagram import DiagramScene


class CmdEditPortPin(CmdSceneItem[PortPinMixin]):
    @dataclass
    class PortPinState:
        name      : str
        direction : Direction

    _before : PortPinState
    _after  : PortPinState

    @checked
    def __init__(
        self      : Self,
        scene     : DiagramScene,
        item      : PortPinMixin,
        name      : str,
        direction : Direction
    ) -> None:
        super().__init__(scene, item)
        self._before = self.PortPinState(item.name(), item.direction())
        self._after  = self.PortPinState(name, direction)

    @checked
    def redo(self : Self) -> None:
        self._item.setName(self._after.name)
        self._item.setDirection(self._after.direction)

    @checked
    def undo(self : Self) -> None:
        self._item.setName(self._before.name)
        self._item.setDirection(self._before.direction)


class CmdEditPinNc(CmdSceneItem[PortPinMixin]):
    _before : bool
    _after  : bool

    @checked
    def __init__(
        self   : Self,
        scene  : DiagramScene,
        item   : PortPinMixin,
        enable : bool
    ) -> None:
        super().__init__(scene, item)
        self._before = item.nc()
        self._after  = enable

    @checked
    def redo(self : Self) -> None:
        self._item.setNc(self._after)

    @checked
    def undo(self : Self) -> None:
        self._item.setNc(self._before)


class CmdEditPinDot(CmdSceneItem[PortPinPathItem]):
    _before : bool
    _after  : bool

    @checked
    def __init__(
        self   : Self,
        scene  : DiagramScene,
        item   : PortPinPathItem,
        enable : bool
    ) -> None:
        super().__init__(scene, item)
        self._before = item.dot()
        self._after = enable

    @checked
    def redo(self : Self) -> None:
        self._item.setDot(self._after)
        self._item.update()

    @checked
    def undo(self : Self) -> None:
        self._item.setDot(self._before)
        self._item.update()


class CmdEditPinClk(CmdSceneItem):
    _item   : SymbolPinItem
    _before : bool
    _after  : bool

    @checked
    def __init__(
        self   : Self,
        scene  : DiagramScene,
        item   : SymbolPinItem,
        enable : bool
    ) -> None:
        super().__init__(scene, item)
        self._before = item.clock()
        self._after = enable

    @checked
    def redo(self : Self) -> None:
        self._item.setClock(self._after)
        self._item.update()

    @checked
    def undo(self : Self) -> None:
        self._item.setClock(self._before)
        self._item.update()
