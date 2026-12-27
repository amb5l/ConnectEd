from __future__ import annotations

from typing            import Self
from typing_extensions import override
from enum              import Enum

from PyQt6.QtCore    import Qt, QPointF, QRectF, QXmlStreamWriter
from PyQt6.QtWidgets import QGraphicsPathItem, QMenu
from PyQt6.QtGui     import QAction

from ....app import logger

from ....core.check    import checked
from ....core.required import required
from ....core.types    import Direction, DataKind, RectHandleId, HandleId

from ..properties   import PropertySpec
from ..painter_path import PainterPath

from .role     import FunctionalItem
from .label    import LabelSpec
from .grip     import GripItem, MoveGripItem
from .node     import notifyRenamed
from .gate_pin import GatePinItem, BufGatePinItem, OrGatePinItem

from .mixin.transform import ItemTransformMixin
from .mixin.handle    import ItemRectHandlesMixin
from .mixin.primary   import PrimaryItemMixin

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..views.diagram  import DiagramView


class GateFunc(Enum):
    BUF_INV  = "buffer/inverter"
    AND_NAND = "AND/NAND"
    OR_NOR   = "OR/NOR"
    XOR_XNOR = "XOR/XNOR"


class GateItem(
    FunctionalItem,
    ItemTransformMixin,
    ItemRectHandlesMixin,
    PrimaryItemMixin,
    QGraphicsPathItem
):
    # class attributes
    _PROPERTIES_REFERENCE = {
        "Reference" : PropertySpec["GateItem"](
            kind   = DataKind.STR,
            worthy = lambda self: self.reference() != "",
            getter = lambda self: self.reference(),
            setter = lambda self, value: self.setReference(value)
        )
    }
    _LABELS = {
        "Reference" : LabelSpec(
            cleat=RectHandleId.TOP_LEFT, origin=RectHandleId.BOTTOM_LEFT
        )
    }
    _PIN_CLS : type[GatePinItem]
    _XML_CHILDREN = frozenset({
        "Label", "GatePin", "BufGatePin", "OrGatePin",
    })

    @override
    @classmethod
    def settingsName(cls : type[Self]) -> str:
        return "Gate"

    @override
    @classmethod
    def handleGripType(cls, id : HandleId) -> type[GripItem]:
        return MoveGripItem

    # instance attributes
    _reference : str = ""

    @checked
    def __init__(self : Self, fresh : bool = True) -> None:
        super().__init__()
        self.initItem(fresh)
        self.initPath()
        self.updateHandlePositions()

    @override
    def toXmlChildren(
        self : Self,
        xw   : QXmlStreamWriter,
        *,
        pins : bool = True
    ) -> None:
        del pins
        super().toXmlChildren(xw, pins=False)

    def handleRect(self : Self) -> QRectF:
        return self.path().controlPointRect()

    @override
    @checked
    def moveHandleBy(self : Self, id : RectHandleId, d : QPointF) -> None:
        self.moveBy(d.x(), d.y())

    def reference(self : Self) -> str | None:
        return self._reference

    @checked
    def setReference(self : Self, reference : str) -> None:
        self._reference = reference
        notifyRenamed(self)
        self.properties["Reference"].notify()

    @required
    def initPath(self : Self) -> None:
        ...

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
            view.separator(),
            view.action("Appearance...", lambda: view.editAppearance(self)),
        ]


class BufGateItem(GateItem):
    """Buffer/Inverter gate."""

    # class attributes
    _PIN_CLS = BufGatePinItem
    _PROPERTIES_IO = {
        "Output" : PropertySpec["BufGateItem"](
            kind   = DataKind.STR,
            getter = lambda self: self.output(),
            setter = lambda self, value: self.setOutput(value)
        ),
        "Input" : PropertySpec["BufGateItem"](
            kind   = DataKind.STR,
            getter = lambda self: self.input(),
            setter = lambda self, value: self.setInput(value)
        )
    }
    _PROPERTIES = \
        GateItem._PROPERTIES_REFERENCE | \
        _PROPERTIES_IO | \
        ItemTransformMixin._PROPERTIES_NO_ORIGIN | \
        PrimaryItemMixin._PROPERTIES_LINE | \
        PrimaryItemMixin._PROPERTIES_FILL

    # instance attributes
    _input  : GatePinItem
    _output : GatePinItem

    @checked
    def __init__(self : Self, fresh : bool = True) -> None:
        super().__init__(fresh)
        self.setOutput()
        self.setInput()

    def initPath(self : Self) -> None:
        """Output pin node is at (0, 0)."""
        path = PainterPath()
        path.moveTo(-28, -8)
        path.lineTo(-12, 0)
        path.lineTo(-28, 8)
        path.closeSubpath()
        self.setPath(path)

    def output(self : Self) -> str:
        return "" if not hasattr(self, '_output') else \
               "L" if self._output.inverted() else "H"

    @checked
    def setOutput(self : Self, level: str = "H") -> None:
        if not hasattr(self, '_output'):
            self._output = self._PIN_CLS(self)
            self._output.setDirection(Direction.OUT)
            self._output.setName("o")
            self._output.setPos(QPointF(-12, 0))
            self._output.setRotation(180)
        self._output.setInverted(level == "L")
        self.properties["Output"].notify()

    def input(self : Self) -> str:
        return "" if not hasattr(self, '_input') else \
               "L" if self._input.inverted() else "H"

    @checked
    def setInput(self : Self, level : str = "H") -> None:
        if not hasattr(self, '_input'):
            self._input = self._PIN_CLS(self)
            self._input.setDirection(Direction.IN)
            self._input.setName("i")
            self._input.setPos(QPointF(-28, 0))
        self._input.setInverted(level == "L")
        self.properties["Input"].notify()


class LogicGateItem(GateItem):
    """Base class for N:1 logic gates."""

    # class attributes
    _PIN_CLS     = GatePinItem
    _MID_PIN_CLS = GatePinItem  # for extended middle input pin
    _PROPERTIES_IO = {
        "Output" : PropertySpec["LogicGateItem"](
            kind   = DataKind.STR,
            getter = lambda self: self.output(),
            setter = lambda self, value: self.setOutput(value)
        ),
        "Inputs" : PropertySpec["LogicGateItem"](
            kind   = DataKind.STR,
            getter = lambda self: self.inputs(),
            setter = lambda self, value: self.setInputs(value)
        )
    }
    _PROPERTIES = \
        GateItem._PROPERTIES_REFERENCE | \
        _PROPERTIES_IO | \
        ItemTransformMixin._PROPERTIES_NO_ORIGIN | \
        PrimaryItemMixin._PROPERTIES_LINE | \
        PrimaryItemMixin._PROPERTIES_FILL
    _PEN_CAP_STYLE = Qt.PenCapStyle.RoundCap
    _PEN_JOIN_STYLE = Qt.PenJoinStyle.RoundJoin
    _MIN_INPUTS = 2
    _MAX_INPUTS = 99  # as the Gate dialog allows

    @override
    @classmethod
    def resourcesName(cls : type[Self]) -> str:
        return "GateRound"  # gate pen with round cap and round join

    # instance attributes
    _inputs     : list[GatePinItem]
    _input_pool : dict[tuple[int, type[GatePinItem]], GatePinItem]
    _output     : GatePinItem

    @checked
    def __init__(self : Self, width : int | None = None, fresh : bool = True) -> None:
        super().__init__(fresh)
        if fresh:
            self.setOutput()
            if width is not None:
                self.setInputs("H" * width)

    def output(self : Self) -> str:
        return "" if not hasattr(self, '_output') else \
               "L" if self._output.inverted() else "H"

    @checked
    def setOutput(self : Self, level: str = "H") -> None:
        if not hasattr(self, '_output'):
            self._output = self._PIN_CLS(self)
            self._output.setDirection(Direction.OUT)
            self._output.setName("o")
            self._output.setPos(QPointF(-10, 0))
            self._output.setRotation(180)
        self._output.setInverted(level == "L")
        self.properties["Output"].notify()

    def inputs(self : Self) -> str:
        return "" if not hasattr(self, '_inputs') else \
               "".join(["L" if pin.inverted() else "H" for pin in self._inputs])

    @classmethod
    def inputsError(cls : type[Self], levels : object) -> str | None:
        """Why ``levels`` cannot be a gate's inputs, or None if it can."""
        if not isinstance(levels, str) \
        or not cls._MIN_INPUTS <= len(levels) <= cls._MAX_INPUTS \
        or set(levels) - {"H", "L"}:
            return (
                f"Inputs must be {cls._MIN_INPUTS} to {cls._MAX_INPUTS} "
                "letters, one for each input: H (active high) or L (active low)"
            )
        return None

    @checked
    def setInputs(self : Self, levels : str) -> None:
        """Set the number of inputs and which of them are inverted.

        An input pin is the same object whenever the gate has it, so that undo
        brings back the very pin a wire was detached from. A pin the gate no
        longer has leaves the scene and is kept for the next time.
        """
        if (error := self.inputsError(levels)) is not None:
            logger().error(error)
            return
        w = len(levels)
        pins : list[GatePinItem] = []
        for i, level in enumerate(levels):
            pin_cls = self._PIN_CLS
            if (w % 2) and (i == w // 2):
                pin_cls = self._MID_PIN_CLS
            pin = self._inputPin(i, pin_cls)
            a = 0 if w % 2 == 1 or i < w // 2 else 1 # skip/don't center
            y = 10 * (-(w // 2) + i + a)
            pin.setPos(QPointF(-30, y))
            pin.setInverted(level == "L")
            pins.append(pin)
        for pin in getattr(self, '_inputs', []):
            if pin not in pins:
                pin.setParentItem(None)
                if (scene := pin.scene()) is not None:
                    scene.removeItem(pin)
        self._inputs = pins
        self.initPath()
        if w > 3:
            # widen gate input side
            path = self.path()
            y = 10 * (w // 2)
            path.moveTo(-30, -y)
            path.lineTo(-30, -10)
            path.moveTo(-30, y)
            path.lineTo(-30, 10)
            self.setPath(path)
        self.updateHandlePositions()
        self.properties["Inputs"].notify()

    def _inputPin(self : Self, index : int, pin_cls : type[GatePinItem]) -> GatePinItem:
        """The input pin of this class at this index, made on first use."""
        if not hasattr(self, '_input_pool'):
            self._input_pool = {}
        pin = self._input_pool.get((index, pin_cls))
        if pin is None:
            pin = pin_cls(self)
            pin.setDirection(Direction.IN)
            pin.setName(f"i{index+1}")
            self._input_pool[(index, pin_cls)] = pin
        elif pin.parentItem() is not self:
            pin.setParentItem(self)
        return pin


class AndGateItem(LogicGateItem):
    _VHDL_OPERATOR = "and"

    def initPath(self : Self) -> None:
        path = PainterPath()
        path.moveTo(-30, -10)
        path.lineTo(-20, -10)
        path.arcSpanTo(-20, 10, -180)
        path.lineTo(-30, 10)
        path.closeSubpath()
        self.setPath(path)


class OrGateItem(LogicGateItem):
    _MID_PIN_CLS = OrGatePinItem
    _VHDL_OPERATOR = "or"

    def initPath(self : Self) -> None:
        path = PainterPath()
        path.moveTo(-30, -10)
        path.lineTo(-26, -10)
        path.arcSpanTo(-10, 0, -60)
        path.arcSpanTo(-26, 10, -60)
        path.lineTo(-30, 10)
        path.arcSagittaTo(-30, -10, 4)
        path.closeSubpath()
        self.setPath(path)

    @override
    @checked
    def setInputs(self : Self, levels : str) -> None:
        super().setInputs(levels)
        if not hasattr(self, '_inputs'):
            return  # bad levels, on a gate that has no inputs yet
        if len(self._inputs) % 2 == 1:  # odd width => center input
            # tweak position of center input
            i = len(self._inputs) // 2
            self._inputs[i].setPos(QPointF(-26, 0))


class XorGateItem(OrGateItem):
    _VHDL_OPERATOR = "xor"

    @override
    def initPath(self : Self) -> None:
        path = PainterPath()
        path.moveTo(-26, -10)
        path.arcSpanTo(-10, 0, -60)
        path.arcSpanTo(-26, 10, -60)
        path.arcSagittaTo(-26, -10, 4)
        path.closeSubpath()
        path.moveTo(-30, -10)
        path.arcSagittaTo(-30, 10, -4)
        path.arcSagittaTo(-30, -10, 4)
        path.closeSubpath()
        self.setPath(path)
