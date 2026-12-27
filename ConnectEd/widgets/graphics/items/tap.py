from __future__ import annotations

from typing            import Self
from typing_extensions import override

from PyQt6.QtCore    import QPointF, QLineF
from PyQt6.QtWidgets import QGraphicsLineItem, QMenu
from PyQt6.QtGui     import QAction

from ....core.defs  import PITCH
from ....core.types import NetKind, DataKind, RectHandleId, TapHandleId
from ....core.check import checked

from ..properties import PropertySpec

from .label  import LabelSpec
from .role   import FunctionalItem
from .handle import HandleItem
from .grip   import MoveGripItem
from .node   import TapMajorNodeItem, TapMinorNodeItem, notifyRenamed

from .mixin.transform import ItemTransformMixin
from .mixin.paint     import ItemPaintMixin
from .mixin.primary   import PrimaryItemMixin

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..views.diagram  import DiagramView
    from ..scenes.diagram import DiagramScene


class TapItem(
    FunctionalItem,
    ItemTransformMixin,
    ItemPaintMixin,
    PrimaryItemMixin,
    QGraphicsLineItem
):
    # class attributes
    _LINE = QLineF(0, 0, PITCH, PITCH)
    _PROPERTIES_SUFFIX = {
        "Suffix" : PropertySpec["TapItem"](
            kind   = DataKind.STR,
            worthy = lambda self: self.suffix() != "",
            getter = lambda self: self.suffix(),
            setter = lambda self, value: self.setSuffix(value)
        )
    }
    _PROPERTIES =_PROPERTIES_SUFFIX | ItemTransformMixin._PROPERTIES_NO_ORIGIN
    _LABELS = {
        "Suffix" : LabelSpec(
            cleat=TapHandleId.SUFFIX, origin=RectHandleId.MIDDLE_LEFT
        )
    }
    _XML_CHILDREN = frozenset({"Label"})

    @classmethod
    def handleIdType(cls) -> type[TapHandleId]:
        return TapHandleId

    @classmethod
    def handleIdKind(cls) -> DataKind:
        return DataKind.TAP_HANDLE

    # instance attributes
    _suffix      : str
    _line        : QLineF
    _major_node  : TapMajorNodeItem
    _minor_node  : TapMinorNodeItem
    _net_kind    : NetKind


    @checked
    def __init__(
        self  : Self,
        pos   : QPointF | None = None,
        fresh : bool = True
    ) -> None:
        QGraphicsLineItem.__init__(self)
        # The place tool constructs the item, then setPos to the cursor.
        self.setPos(QPointF() if pos is None else pos)
        self.setLine(self._LINE)
        # properties read this while building the suffix label
        self._suffix = ""
        self.initItem(fresh)
        self._major_node = TapMajorNodeItem(self)
        self._major_node.setPos(0, 0)
        self._minor_node = TapMinorNodeItem(self)
        self._minor_node.setPos(PITCH, PITCH)
        self._net_kind = NetKind.UNRESOLVED

    @override
    @checked
    def onSettingsChanged(self : Self) -> None:
        if (scene := self.scene()) is not None:
            self.onSceneChanged(scene)

    @override
    def _resourceKey(self : Self) -> tuple[NetKind, bool]:
        return (self._net_kind, self.isSelected())

    @override
    @checked
    def onSceneChanged(self : Self, scene : DiagramScene | None) -> None:
        if scene is None:
            return
        self.setPen(scene.resources.pen("Tap", self._resourceKey()))

    @checked
    def onConnectivityChanged(self : Self) -> None:
        # update self._state based on self._node1 and self._node2
        pass

    @override
    @checked
    def initHandles(self : Self) -> None:
        self._handles = {
            TapHandleId.SUFFIX : HandleItem(
                id       = TapHandleId.SUFFIX,
                pos      = QPointF(0, 5),
                grip_cls = MoveGripItem,
                parent   = self
            )
        }

    def moveHandleBy(self : Self, _, d : QPointF) -> None:
        self.setPos(self.pos() + d)

    @checked
    def majorNode(self : Self) -> TapMajorNodeItem:
        return self._major_node

    @checked
    def minorNode(self : Self) -> TapMinorNodeItem:
        return self._minor_node

    @checked
    def suffix(self : Self) -> str:
        return self._suffix

    @checked
    def setSuffix(self : Self, suffix : str) -> None:
        self._suffix = suffix
        notifyRenamed(self)
        self.properties["Suffix"].notify()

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
        ]
