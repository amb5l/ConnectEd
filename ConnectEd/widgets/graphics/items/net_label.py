from __future__ import annotations

from typing            import Self
from typing_extensions import override

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QGraphicsItem, QMenu
from PyQt6.QtGui     import QAction, QColor

from ....core.defs  import PITCH, WIDTH
from ....core.check import checked
from ....core.types import AlignH, AlignV, HandleId, RectHandleId, DataKind
from ....core.utils import val2str

from ..properties     import PropertySpec, propertySpecs

from .role import FunctionalItem
from .text import BaseTextItem
from .grip import GripShape

from .mixin.transform import ItemTransformMixin

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...dialogs.items.net_label import NetLabelItemDialog
    from ..scenes.diagram           import DiagramScene
    from ..views.diagram            import DiagramView
    from ..scenes.diagram.netlist   import Netlist


class NetLabelItem(FunctionalItem, BaseTextItem):
    # class attributes
    _ORIGIN = RectHandleId.BOTTOM_LEFT
    _ORIGIN_GRIP_SHAPE = GripShape.HOTSPOT

    _PROPERTIES_NAME_VALUE = {
        "Name" : PropertySpec["NetLabelItem"](
            kind   = DataKind.STR,
            getter = lambda self: self.name(),
            setter = lambda self, value: self.setName(value)
        ),
        "Value" : PropertySpec["NetLabelItem"](
            kind   = DataKind.STR,
            getter = lambda self: self.value(),
            setter = lambda self, value: self.setValue(value)
        )
    }
    _PROPERTIES_LABEL_ALIGN = {
        "AlignH" : PropertySpec["NetLabelItem"](
            kind   = DataKind.ALIGN_H,
            worthy = lambda self: self.alignH() != AlignH.LEFT,
            getter = lambda self: self.alignH(),
            setter = lambda self, value: self.setAlignH(value)
        ),
        "AlignV" : PropertySpec["NetLabelItem"](
            kind    = DataKind.ALIGN_V,
            worthy  = lambda self: self.alignV() != AlignV.MIDDLE,
            default = lambda self: AlignV.MIDDLE,
            getter  = lambda self: self.alignV(),
            setter  = lambda self, value: self.setAlignV(value)
        )
    }
    _PROPERTIES_LABEL_SIZE = {
        "Width" : PropertySpec["NetLabelItem"](
            kind   = DataKind.SIZE,
            worthy = lambda self: self.width() >= 0.0,
            getter = lambda self: self.width(),
            setter = lambda self, value: self.setWidth(value)
        ),
        "Height" : PropertySpec["NetLabelItem"](
            kind    = DataKind.SIZE,
            worthy  = lambda self: self.height() != PITCH,
            default = lambda self: float(PITCH),
            getter  = lambda self: self.height(),
            setter  = lambda self, value: self.setHeight(value)
        )
    }
    _PROPERTIES = \
        propertySpecs(_PROPERTIES_NAME_VALUE)               | \
        propertySpecs(BaseTextItem._PROPERTIES_POS)         | \
        propertySpecs(BaseTextItem._PROPERTIES_ROTATE)      | \
        propertySpecs(BaseTextItem._PROPERTIES_MIRROR)      | \
        propertySpecs(BaseTextItem._PROPERTIES_RECT_ORIGIN) | \
        propertySpecs(_PROPERTIES_LABEL_ALIGN)              | \
        propertySpecs(_PROPERTIES_LABEL_SIZE)               | \
        propertySpecs(BaseTextItem._PROPERTIES_PADDING)     | \
        propertySpecs(BaseTextItem._PROPERTIES_TYPOGRAPHY)

    # instance attributes
    _name    : str
    _value   : str
    _defer   : bool           = False  # defer netlist notification when true (for move preview)
    _netlist : Netlist | None = None   # the one that lists this label

    @checked
    def __init__(
        self       : Self,
        name       : str                  = "",
        value      : str                  = "",
        pos        : QPointF       | None = None,
        rotation   : float                = 0.0,
        mirror_h   : bool                 = False,
        mirror_v   : bool                 = False,
        autoflip   : bool                 = True,
        origin     : RectHandleId         = RectHandleId.BOTTOM_LEFT,
        align_h    : AlignH               = AlignH.LEFT,
        align_v    : AlignV               = AlignV.MIDDLE,
        width      : float                = -1.0,
        height     : float                = PITCH,
        pad_left   : float                = 2 * WIDTH,
        pad_right  : float                = 2 * WIDTH,
        pad_top    : float                = 0.0,
        pad_bottom : float                = 0.0,
        color      : QColor        | None = None,
        font       : str           | None = None,
        size       : float         | None = None,
        bold       : bool          | None = None,
        italic     : bool          | None = None,
        underline  : bool          | None = None,
        fresh      : bool                 = True,
        parent     : QGraphicsItem | None = None
    ) -> None:
        super().__init__(
            pos        = pos,
            rotation   = rotation,
            mirror_h   = mirror_h,
            mirror_v   = mirror_v,
            autoflip   = autoflip,
            origin     = origin,
            align_h    = align_h,
            align_v    = align_v,
            width      = width,
            height     = height,
            pad_left   = pad_left,
            pad_right  = pad_right,
            pad_top    = pad_top,
            pad_bottom = pad_bottom,
            color      = color,
            font       = font,
            size       = size,
            bold       = bold,
            italic     = italic,
            underline  = underline,
            fresh      = fresh,
            parent     = parent
        )
        self._name  = name
        self._value = value
        self.onTextChanged()

    @override
    def onSceneChanged(self : Self, scene : DiagramScene | None) -> None:
        netlist = None if scene is None else scene.netlist
        if self._netlist is not netlist:
            if self._netlist is not None:
                self._netlist.removeNetLabel(self)
            if netlist is not None:
                netlist.addNetLabel(self)
            self._netlist = netlist
        super().onSceneChanged(scene)

    def originScenePos(self : Self) -> QPointF:
        """Where the label attaches to a wire. Not @checked: the netlist asks
        this of every label to find those on a wire."""
        return self._handles[self._origin].scenePos()

    def onPositionChanged(
        self : Self,
        pos  : QPointF | None = None
    ) -> None:
        ItemTransformMixin.onPositionChanged(self, pos)
        if not self._defer:
            self._notifyNetlist()

    @checked
    def setOrigin(self : Self, id : HandleId) -> None:
        super().setOrigin(id)
        self._notifyNetlist()

    def onTextChanged(self : Self) -> None:
        text = val2str(self.value())
        if text == "":
            text = f"<{self._name}>"
        super().setText(text)

    def text(self : Self) -> str:
        raise NotImplementedError("text() is not implemented")

    @checked
    def setText(self : Self, text : str) -> None:
        raise NotImplementedError("setText() is not implemented")

    def block(self : Self) -> bool:
        raise NotImplementedError("block() is not implemented")

    @checked
    def setBlock(self : Self, block : bool) -> None:
        raise NotImplementedError("setBlock() is not implemented")

    def name(self : Self) -> str:
        return self._name

    @checked
    def setName(self : Self, name : str) -> None:
        self._name = name
        self.onTextChanged()
        self._notifyNetlist()
        self.properties["Name"].notify()

    def value(self : Self) -> str:
        return self._value

    @checked
    def setValue(self : Self, value : str) -> None:
        self._value = value
        self.onTextChanged()
        self._notifyNetlist()
        self.properties["Value"].notify()

    @checked
    def applyDialog(self : Self, dialog : NetLabelItemDialog) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        self._applyDialogCommon(dialog)
        name  = dialog.getName()
        value = dialog.getValue()
        if isinstance(name, str):  self.setName(name)
        if isinstance(value, str): self.setValue(value)

    @checked
    def ctxMenuItems(
        self : Self,
        view : DiagramView,
        spos : QPointF
    ) -> list[QAction | QMenu]:
        return [
            *self.autoSizeActions(view),
            view.separator(),
            view.action("Appearance...", lambda: view.editAppearance(self)),
            view.action("Properties...", lambda: view.editItemProperties(self))
        ]

    def _notifyNetlist(self : Self) -> None:
        if (scene := self.scene()) is None:
            return
        from ..scenes.diagram import DiagramScene
        if not isinstance(scene, DiagramScene):
            return
        netlist = scene.netlist
        if hasattr(netlist, "onNetLabelChanged"):
            netlist.onNetLabelChanged(self)
