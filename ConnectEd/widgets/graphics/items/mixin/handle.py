from __future__ import annotations

from typing import Self, cast

from PyQt6.QtCore    import QPointF, QRectF
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsRectItem, QGraphicsEllipseItem

from .....core.check    import checked
from .....core.defs     import PITCH
from .....core.required import required
from .....core.types    import HandleId, RectHandleId, DataKind

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..handle import HandleItem
    from ..grip   import GripItem


def resizedRect(rect : QRectF, id : RectHandleId, d : QPointF) -> QRectF:
    """A rectangle after one of its edges or corners has moved by an offset.
    The opposite one stays where it is, and may be passed."""
    def resized(
        low    : float,
        high   : float,
        delta  : float,
        before : bool,
        after  : bool
    ) -> tuple[float, float]:
        """Move one end of a span."""
        if not before and not after:
            return low, high
        fixed, moved = (high, low + delta) if before else (low, high + delta)
        size = max(abs(moved - fixed), PITCH)
        if moved < fixed or (moved == fixed and before):
            return fixed - size, fixed
        return fixed, fixed + size

    name = id.value
    x1, x2 = resized(
        rect.left(), rect.right(), d.x(), "Left" in name, "Right" in name
    )
    y1, y2 = resized(
        rect.top(), rect.bottom(), d.y(), "Top" in name, "Bottom" in name
    )
    return QRectF(x1, y1, x2 - x1, y2 - y1)


class ItemHandlesMixin:
    # instance attributes
    _handles : dict[HandleId, HandleItem]

    @classmethod
    @required
    def handleIdType(cls) -> type[HandleId]:
        ...

    @classmethod
    @required
    def handleIdKind(cls) -> DataKind:
        ...

    @classmethod
    @required
    def handleGripType(cls, id : HandleId) -> type[GripItem]:
        ...

    def initHandles(self : Self) -> None:
        from ..handle import HandleItem
        self._handles = {}
        for id in self.handleIdType():
            self._handles[id] = HandleItem(
                id=id,
                grip_cls=self.handleGripType(id),
                parent=cast(QGraphicsItem, self)
            )

    def handles(self : Self) -> dict[HandleId, HandleItem]:
        return self._handles

    @checked
    def getHandle(self : Self, id : HandleId | str) -> HandleItem:
        if isinstance(id, str):
            key = self.handleIdType()(id)
        else:
            key = id
        return self._handles[key]

    def setGripsVisible(self : Self, visible : bool) -> None:
        from .select import ItemSelectMixin
        select_mode = self.selectMode() if isinstance(self, ItemSelectMixin) \
            else 0
        for h in self._handles.values():
            h.grip().setVisible(visible and select_mode == 0)


class ItemRectHandlesMixin(ItemHandlesMixin):
    # class attributes
    _RESIZE_GRIP_CLS : type[GripItem] | None = None  # None => ResizeGripItem

    @classmethod
    def handleIdType(cls) -> type[RectHandleId]:
        return RectHandleId

    @classmethod
    def handleIdKind(cls) -> DataKind:
        return DataKind.RECT_HANDLE

    @classmethod
    def handleGripType(cls, id : HandleId) -> type[GripItem]:
        """A move grip in the middle and resize grips round the edge. An item
        whose resize needs more than the grip's position to undo names its
        own resize grip class as ``_RESIZE_GRIP_CLS``."""
        from ..grip import MoveGripItem, ResizeGripItem
        if id == RectHandleId.MIDDLE_CENTER:
            return MoveGripItem
        return cls._RESIZE_GRIP_CLS or ResizeGripItem

    @required
    def handleRect(self : Self) -> QRectF:
        ...

    def updateHandlePositions(self : Self) -> None:
        from .transform import ItemTransformMixin
        rect = self.handleRect()
        x0 = rect.topLeft().x()
        y0 = rect.topLeft().y()
        w = rect.width()
        h = rect.height()
        for id in RectHandleId:
            name = id.value
            x = 1.0 if "Right" in name else 0.5 if "Center" in name else 0.0
            y = 1.0 if "Bottom" in name else 0.5 if "Middle" in name else 0.0
            self._handles[id].setPos(QPointF(x0 + (x * w), y0 + (y * h)))
        if isinstance(self, ItemTransformMixin) and hasattr(self, "_ORIGIN"):
            self.updateTransform()

    @checked
    def moveHandleBy(
        self : Self,
        id   : RectHandleId,
        d    : QPointF
    ) -> None:
        """Move or resize the item by moving a handle by a scene offset."""
        from .transform import ItemTransformMixin, offsetFromScene
        if not isinstance(self, QGraphicsItem) \
        or not isinstance(self, ItemTransformMixin):
            raise TypeError("Bad host")
        if id == RectHandleId.MIDDLE_CENTER:
            self.moveBy(d.x(), d.y())
        else:
            self.resizeHandleBy(id, offsetFromScene(self, d))

    @checked
    def resizeHandleBy(
        self : Self,
        id   : RectHandleId,
        d    : QPointF
    ) -> None:
        """Move an edge or a corner by an offset in the item's own directions.
        The opposite one stays where it is in the scene."""
        from ..base_rect import BaseRectangleMixin
        if not isinstance(self, QGraphicsRectItem | QGraphicsEllipseItem) \
        or not isinstance(self, BaseRectangleMixin):
            raise TypeError("Bad host")

        rect = self.rect()
        new  = resizedRect(rect, id, d)
        corner = self.mapToParent(new.topLeft())
        rect.setSize(new.size())
        self.setRect(rect)
        # That moved the point the item turns about, and so the item
        self.setPos(self.pos() + corner - self.mapToParent(rect.topLeft()))
