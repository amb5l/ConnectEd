from __future__ import annotations

from typing            import Self
from typing_extensions import override

from PyQt6.QtCore    import QPointF, QLineF
from PyQt6.QtWidgets import QGraphicsLineItem, QMenu
from PyQt6.QtGui     import QAction

from ....core.check import checked
from ....core.types import HandleId, LineHandleId, DataKind

from ..properties     import PropertySpec

from .role   import DecorativeItem
from .handle import HandleItem
from .grip   import GripItem, ResizeGripItem

from .mixin.transform import ItemTransformMixin, offsetFromScene
from .mixin.primary   import PrimaryItemMixin

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..views.diagram import DiagramView


class LineItem(
    DecorativeItem,
    ItemTransformMixin,
    PrimaryItemMixin,
    QGraphicsLineItem
):
    # class attributes
    _PROPERTIES_XY = {
        "X1" : PropertySpec["LineItem"](
            kind   = DataKind.FLOAT,
            getter = lambda self: self.x1(),
            setter = lambda self, value: self.setX1(value)
        ),
        "Y1" : PropertySpec["LineItem"](
            kind   = DataKind.FLOAT,
            getter = lambda self: self.y1(),
            setter = lambda self, value: self.setY1(value)
        ),
        "X2" : PropertySpec["LineItem"](
            kind   = DataKind.FLOAT,
            getter = lambda self: self.x2(),
            setter = lambda self, value: self.setX2(value)
        ),
        "Y2" : PropertySpec["LineItem"](
            kind   = DataKind.FLOAT,
            getter = lambda self: self.y2(),
            setter = lambda self, value: self.setY2(value)
        )
    }
    # X2 and Y2 are where P2 would be if the line were not rotated about P1
    _PROPERTIES = \
        _PROPERTIES_XY | \
        ItemTransformMixin._PROPERTIES_ROTATE | \
        PrimaryItemMixin._PROPERTIES_LINE

    @classmethod
    def handleIdType(cls) -> type[LineHandleId]:
        return LineHandleId

    @classmethod
    def handleIdKind(cls) -> DataKind:
        return DataKind.LINE_HANDLE

    @classmethod
    def handleGripType(cls, id : HandleId) -> type[GripItem]:
        return ResizeGripItem

    # instance attributes
    _line : QLineF

    _line_color = None  # enable per-item appearance control
    _line_width = None  # enable per-item appearance control
    _line_style = None  # enable per-item appearance control

    @checked
    def __init__(
        self  : Self,
        p1    : QPointF | None = None,
        p2    : QPointF | None = None,
        fresh : bool = True
    ) -> None:
        QGraphicsLineItem.__init__(self)
        self.initItem(fresh)
        p1 = p1 or QPointF()
        p2 = p2 or p1
        self._line = QLineF()
        self.setPoints(p1, p2)

    @override
    @checked
    def initHandles(self : Self) -> None:
        self._handles = {
            LineHandleId.P1 : HandleItem(
                id       = LineHandleId.P1,
                pos      = QPointF(0, 0),
                grip_cls = ResizeGripItem,
                parent   = self
            ),
            LineHandleId.P2 : HandleItem(
                id       = LineHandleId.P2,
                pos      = QPointF(0, 0),
                grip_cls = ResizeGripItem,
                parent   = self
            )
        }

    @checked
    def moveHandleBy(
        self : Self,
        id   : LineHandleId,
        d    : QPointF
    ) -> None:
        """Move one end by a scene offset. The other stays where it is."""
        span  = self.line().p2()  # in the line's own directions
        delta = offsetFromScene(self, d)
        match id:
            case LineHandleId.P1:
                self.moveBy(d.x(), d.y())
                self.setPoints(self.pos(), self.pos() + span - delta)
            case LineHandleId.P2:
                self.setPoints(self.pos(), self.pos() + span + delta)

    @override
    @checked
    def onPositionChanged(self : Self, _pos : QPointF | None = None) -> None:
        # A line has no X/Y properties: its position is P1, and P2 is stored
        # relative to it, so a move changes both endpoints.
        for name in ("X1", "Y1", "X2", "Y2"):
            self.properties[name].notify()

    def updateHandles(self : Self) -> None:
        self._handles[LineHandleId.P2].setPos(self._line.p2())

    def p1(self : Self) -> QPointF:
        return self.pos()

    @checked
    def setP1(self : Self, pos : QPointF) -> None:
        self.setPoints(pos, self.p2())

    def x1(self : Self) -> float:
        return self.p1().x()

    @checked
    def setX1(self : Self, value : float) -> None:
        self.setP1(QPointF(value, self.p1().y()))
        self.properties["X1"].notify()

    def y1(self : Self) -> float:
        return self.p1().y()

    @checked
    def setY1(self : Self, value : float) -> None:
        self.setP1(QPointF(self.p1().x(), value))
        self.properties["Y1"].notify()

    def p2(self : Self) -> QPointF:
        return self.pos() + self.line().p2()

    @checked
    def setP2(self : Self, pos : QPointF) -> None:
        self.setPoints(self.p1(), pos)

    def x2(self : Self) -> float:
        return self.p2().x()

    @checked
    def setX2(self : Self, value : float) -> None:
        self.setP2(QPointF(value, self.p2().y()))
        self.properties["X2"].notify()

    def y2(self : Self) -> float:
        return self.p2().y()

    @checked
    def setY2(self : Self, value : float) -> None:
        self.setP2(QPointF(self.p2().x(), value))
        self.properties["Y2"].notify()

    @checked
    def setPoints(self : Self, p1 : QPointF, p2 : QPointF) -> None:
        self.setPos(p1)
        self._line.setP2(p2-p1)
        self.setLine(self._line)
        self.updateHandles()

    @checked
    def ctxMenuItems(
        self : Self,
        view : DiagramView,
        spos : QPointF
    ) -> list[QAction | QMenu]:
        return [
            view.action("Appearance...", lambda: view.editAppearance(self)),
            view.action("Properties...", lambda: view.editItemProperties(self))
        ]
