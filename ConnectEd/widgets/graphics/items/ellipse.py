from PyQt6.QtWidgets import QGraphicsEllipseItem

from .role      import DecorativeItem
from .base_rect import BaseRectangleMixin, RectResizeGripItem


class EllipseItem(DecorativeItem, BaseRectangleMixin, QGraphicsEllipseItem):
    # class attributes
    _RESIZE_GRIP_CLS = RectResizeGripItem


class SymbolEllipseItem(EllipseItem):
    pass
