from __future__ import annotations

from typing import Self

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QMenu
from PyQt6.QtGui     import QAction

from ....core.defs  import PITCH
from ....core.types import HandleId, RectHandleId, PortHandleId, DataKind
from ....core.check import checked

from .label    import LabelSpec
from .grip     import GripItem, MoveGripItem, ResizeGripItem
from .port_pin import PortPinArrowItem, PortPinLineItem

from .mixin.transform import ItemTransformMixin

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..views.diagram import DiagramView


class PortArrowItem(PortPinArrowItem):
    pass


class PortItem(ItemTransformMixin, PortPinLineItem):
    # class attributes
    _NODE_POS  = 0
    _ARROW_CLS = PortArrowItem
    _ARROW_POS = PITCH
    _PROPERTIES = \
        PortPinLineItem._PROPERTIES | \
        ItemTransformMixin._PROPERTIES_NO_ORIGIN
    _LABELS = {
        "Name" : LabelSpec(
            cleat=PortHandleId.NAME, origin=RectHandleId.MIDDLE_LEFT
        )
    }
    _XML_CHILDREN = frozenset({"Label"})

    @classmethod
    def handleIdType(cls) -> type[PortHandleId]:
        return PortHandleId

    @classmethod
    def handleIdKind(cls) -> DataKind:
        return DataKind.PORT_HANDLE

    @classmethod
    def handleGripType(cls, id : HandleId) -> type[GripItem]:
        return MoveGripItem if id == PortHandleId.NODE else ResizeGripItem

    @checked
    def moveHandleBy(self : Self, _ : PortHandleId, d : QPointF) -> None:
        self.setPos(self.pos() + d)

    @checked
    def ctxMenuItems(
        self : Self,
        view : DiagramView,
        spos : QPointF
    ) -> list[QAction | QMenu]:
        return [
            view.action(
                "Rotate CW", lambda: view.editRotateCW(items=[self]), shortcut="]"
            ),
            view.action(
                "Rotate CCW", lambda: view.editRotateCCW(items=[self]), shortcut="["
            ),
            view.action("Edit...", lambda: view.editPort(self)),
            view.action(
                "No Connect",
                lambda: view.editPinNc(item=self, enable=not self._nc),
                checked=self._nc
            ),
            view.separator(),
            view.action("Properties...", lambda: view.editItemProperties(self))
        ]
