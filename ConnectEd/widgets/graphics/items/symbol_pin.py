from __future__ import annotations

from typing            import Self
from typing_extensions import override

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QMenu
from PyQt6.QtGui     import QAction

from ....core.defs  import PITCH
from ....core.types import RectHandleId, SymbolPinHandleId, HandleId, DataKind
from ....core.check import checked

from .label    import LabelSpec
from .handle   import HandleItem
from .grip     import GripItem, MoveGripItem
from .port_pin import PortPinArrowItem, PortPinMixin, PortPinPathItem

from .mixin.edge_loc import ItemEdgeLocChildMixin

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..views.diagram import DiagramView


class SymbolPinArrowItem(PortPinArrowItem):
    pass


class SymbolPinItem(ItemEdgeLocChildMixin, PortPinPathItem):
    # class attributes
    _NODE_POS   = -PITCH
    _ARROW_CLS  = SymbolPinArrowItem
    _ARROW_POS  = 0
    # Placed by edge and offset, like a block pin: none of the free-position
    # properties (X, Y, Rotation, MirrorH, MirrorV) that a gate pin has.
    _PROPERTIES = \
        PortPinMixin._PROPERTIES | \
        PortPinMixin._PROPERTIES_NC | \
        PortPinPathItem._PROPERTIES_DOT_CLK | \
        ItemEdgeLocChildMixin._PROPERTIES
    _LABELS = {
        "Name" : LabelSpec(
            cleat=SymbolPinHandleId.NAME, origin=RectHandleId.MIDDLE_LEFT
        )
    }
    _XML_CHILDREN = frozenset({"Label"})

    @classmethod
    def handleIdType(cls) -> type[SymbolPinHandleId]:
        return SymbolPinHandleId

    @classmethod
    def handleIdKind(cls) -> DataKind:
        return DataKind.SYMBOL_PIN_HANDLE

    @classmethod
    def handleGripType(cls, id : HandleId) -> type[GripItem]:
        return MoveGripItem

    @override
    @checked
    def initHandles(self : Self) -> None:
        PortPinPathItem.initHandles(self)
        self._handles[SymbolPinHandleId.ORIGIN] = HandleItem(
            id       = SymbolPinHandleId.ORIGIN,
            pos      = QPointF(0, 0),
            grip_cls = MoveGripItem,
            parent   = self
        )

    @checked
    def ctxMenuItems(
        self : Self,
        view : DiagramView,
        spos : QPointF
    ) -> list[QAction | QMenu]:
        from ..views.symbol import SymbolView
        if isinstance(view, SymbolView):
            return [
                view.action(
                    "Dot",
                    lambda: view.editPinDot(
                        item=self, enable=not self._dot
                    ),
                    checked=self._dot
                ),
                view.action(
                    "Clock",
                    lambda: view.editPinClk(
                        item=self, enable=not self._clock
                    ),
                    checked=self._clock
                ),
                view.action(
                    "No Connect",
                    lambda: view.editPinNc(item=self, enable=not self._nc),
                    checked=self._nc
                )
            ]
        else:
            # The pins of a placed symbol follow its definition, and are not
            # saved with the diagram, so this only shows the definition's mark.
            return [
                view.action(
                    "No Connect",
                    lambda: None,
                    checked=self._nc,
                    enabled=False
                )
            ]
