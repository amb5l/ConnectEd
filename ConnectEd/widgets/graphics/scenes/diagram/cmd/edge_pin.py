from typing import Self

from PyQt6.QtWidgets import QGraphicsItem

from ......core.check import checked
from ......core.types import EdgeLoc

from ....items.edge_pin import EdgePinItem, EdgePinParentItem

from ..cmd              import CmdBase


class CmdEdgePinBase(CmdBase):
    """Base class for commands that work with a pin of a block or a symbol."""

    # instance attributes
    _parent : EdgePinParentItem
    _pin    : EdgePinItem

    @checked
    def __init__(
        self   : Self,
        parent : EdgePinParentItem,
        pin    : EdgePinItem
    ) -> None:
        super().__init__()
        self._parent = parent
        self._pin = pin


class CmdAddEdgePin(CmdEdgePinBase):
    """Command to add a pin to a block or a symbol."""

    @checked
    def redo(self : Self) -> None:
        self._pin.setParentItem(self._parent)

    @checked
    def undo(self : Self) -> None:
        dropPin(self._pin)


class CmdDeleteEdgePin(CmdEdgePinBase):
    """Command to delete a pin from a block or a symbol."""

    # instance attributes
    _above : QGraphicsItem | None  # the parent's next part in stacking order

    @checked
    def redo(self : Self) -> None:
        parts = self._parent.childItems()
        self._above = next((
            part for part in parts[parts.index(self._pin) + 1:]
            if part.zValue() == self._pin.zValue()
        ), None)
        dropPin(self._pin)

    @checked
    def undo(self : Self) -> None:
        self._pin.setParentItem(self._parent)
        if self._above is not None:  # pins are saved in this order
            self._pin.stackBefore(self._above)


class CmdMoveEdgePins(CmdBase):
    """Command to move pins round the outline of their block or symbol."""

    # instance attributes
    _after  : dict[EdgePinItem, EdgeLoc] # locations after
    _before : dict[EdgePinItem, EdgeLoc] # locations before

    @checked
    def __init__(
        self   : Self,
        after  : dict[EdgePinItem, EdgeLoc],
        before : dict[EdgePinItem, EdgeLoc]
    ) -> None:
        super().__init__()
        self._after = after
        self._before = before

    @checked
    def redo(self : Self) -> None:
        for pin, loc in self._after.items():
            pin.setLoc(loc)

    @checked
    def undo(self : Self) -> None:
        for pin, loc in self._before.items():
            pin.setLoc(loc)


def dropPin(pin : EdgePinItem) -> None:
    """Unparent a pin and take it out of the scene.

    ``setParentItem(None)`` alone leaves the pin as a top-level scene
    item, and the next save writes it as a diagram-level pin.
    """
    scene = pin.scene()
    pin.setParentItem(None)
    if scene is not None:
        scene.removeItem(pin)
