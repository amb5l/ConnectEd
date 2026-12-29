from __future__ import annotations

from typing import Self

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QMenu
from PyQt6.QtGui     import QAction

from ....core.check import checked
from ....core.defs  import PITCH
from ....core.types import HandleId, RectHandleId, BlockPinHandleId, DataKind

from .grip     import GripItem, ResizeGripItem
from .port_pin import PortPinArrowItem, PortPinLineItem
from .label    import LabelSpec

from .mixin.edge_loc import ItemEdgeLocChildMixin

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..views.diagram import DiagramView


class BlockPinArrowItem(PortPinArrowItem):
    pass


class BlockPinItem(ItemEdgeLocChildMixin, PortPinLineItem):
    # class attributes
    _NODE_POS   = -PITCH
    _ARROW_CLS  = BlockPinArrowItem
    _ARROW_POS  = 0
    _PROPERTIES = PortPinLineItem._PROPERTIES | ItemEdgeLocChildMixin._PROPERTIES
    _LABELS = {
        "Name" : LabelSpec(
            cleat=BlockPinHandleId.NAME, origin=RectHandleId.MIDDLE_LEFT
        )
    }
    _XML_CHILDREN = frozenset({"Label"})

    @classmethod
    def handleIdType(cls) -> type[BlockPinHandleId]:
        return BlockPinHandleId

    @classmethod
    def handleIdKind(cls) -> DataKind:
        return DataKind.BLOCK_PIN_HANDLE

    @classmethod
    def handleGripType(cls, id : HandleId) -> type[GripItem]:
        return ResizeGripItem

    @checked
    def ctxMenuItems(
        self : Self,
        view : DiagramView,
        spos : QPointF
    ) -> list[QAction | QMenu]:
        return [
            view.action("Edit...", lambda: view.editBlockPin(self)),
            view.action(
                "No Connect",
                lambda: view.editPinNc(item=self, enable=not self._nc),
                checked=self._nc
            ),
            view.separator(),
            view.action("Properties...", lambda: view.editItemProperties(self))
        ]
