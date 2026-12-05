from __future__ import annotations

from typing          import Self, cast
from collections.abc import Sequence

from PyQt6.QtCore    import Qt, QPointF, QXmlStreamReader
from PyQt6.QtWidgets import QGraphicsItem
from PyQt6.QtGui     import QColor

from ......app import logger

from ......core.check import checked
from ......core.types import NoChange, NO_CHANGE, AlignH, AlignV, \
                             EdgeLoc, Direction, HandleId, RectHandleId
from ......core.undo  import maybeUndoMacro
from ......core.xml   import XmlProtocol

from ....items.grip       import GripItem
from ....items.polyline   import PolylineItem, PolySegItem
from ....items.text       import TextItem
from ....items.port_pin   import PortPinMixin, PortPinPathItem
from ....items.block_pin  import BlockPinItem
from ....items.symbol_pin import SymbolPinItem
from ....items.block      import BlockItem
from ....items.symbol     import SymbolInstanceItem
from ....items.label      import LabelItem
from ....items.segment    import SegmentItem
from ....items.node       import FixedNodeItem, FreeNodeItem
from ....items.mixin      import ItemMixin

from ....items.mixin.move      import ItemMoveMixin
from ....items.mixin.transform import ItemTransformMixin

from ..cmd  import cmdExec, CmdMove, CmdMoveGrip, CmdRotateCW, CmdRotateCCW, \
                   CmdDelete
from ..xml  import diagram_scene_xml_items
from ..host import asDiagramScene

from ..cmd.block_pin import CmdDeleteBlockPin, CmdMoveBlockPins

from ..cmd.edit.pin        import CmdEditPortPin, CmdEditPinDot, CmdEditPinClk
from ..cmd.edit.origin     import CmdEditOrigin
from ..cmd.edit.polyline   import CmdEditPolylineClosed, CmdEditPolySeg
from ..cmd.edit.text       import CmdEditText
from ..cmd.edit.appearance import CmdEditAppearance


def _fixedNodes(item : QGraphicsItem) -> list[FixedNodeItem]:
    """The item's connection nodes: itself, or any of its descendants."""
    nodes : list[FixedNodeItem] = [item] if isinstance(item, FixedNodeItem) else []
    for child in item.childItems():
        nodes.extend(_fixedNodes(child))
    return nodes


class DiagramSceneApiEditMixin:

    @checked
    def editSelectAll(self : Self) -> None:
        """Select every item on the diagram. An item's parts (pins, labels,
        vertices) are not selected separately: they belong to their item."""
        host = asDiagramScene(self)
        items = [
            item for item in host._topItems(host.items())
            if item.isVisible()
            and item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
        ]
        # one selectionChanged for the lot, not one per item
        host.blockSignals(True)
        try:
            for item in items:
                item.setSelected(True)
        finally:
            host.blockSignals(False)
        host.selectionChanged.emit()

    @checked
    def editMove(
        self     : Self,
        items    : QGraphicsItem | list[QGraphicsItem],
        offset   : QPointF,
        slide    : bool = False,
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        if not isinstance(items, list):
            items = [items]
        filtered_items : list[QGraphicsItem] = [
            item for item in items
            if isinstance(item, ItemMixin)
            and isinstance(item, ItemMoveMixin)
            and item.movable()
            and item.topParentItem() not in items
        ]
        cmd = CmdMove(host, filtered_items, offset)
        cmdExec(host, cmd, undoable)

    @checked
    def editMoveGrip(
        self     : Self,
        grip     : GripItem,
        offset   : QPointF,
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        if not grip.movable() or offset == QPointF(0, 0):
            return
        cmd = CmdMoveGrip(host, grip, offset)
        cmdExec(host, cmd, undoable)

    @checked
    def editRotateCW(
        self     : Self,
        items    : QGraphicsItem | list[QGraphicsItem],
        pos      : QPointF       | None = None,  # individual if None, group otherwise
        undoable : bool = False
    ) -> None:
        self._editRotate(items, pos, undoable, clockwise=True)

    @checked
    def editRotateCCW(
        self     : Self,
        items    : QGraphicsItem | list[QGraphicsItem],
        pos      : QPointF       | None = None,  # individual if None, group otherwise
        undoable : bool = False
    ) -> None:
        self._editRotate(items, pos, undoable, clockwise=False)

    def _editRotate(
        self      : Self,
        items     : QGraphicsItem | list[QGraphicsItem],
        pos       : QPointF       | None,
        undoable  : bool,
        clockwise : bool,
    ) -> None:
        """Rotate items a quarter turn: each in place, or as a group about pos.

        Either way, wires that are not turned are left where they are,
        detached from the pins that move.

        A group is turned as Move moves one. Its wires are removed and redrawn
        where the turn takes them, so they join whatever they land on. Wires
        that are not in the group are left where they are, detached from the
        items that turn. Free nodes follow their wires.
        """
        host = asDiagramScene(self)
        if not isinstance(items, list):
            items = [items]
        segments = [item for item in items if isinstance(item, SegmentItem)]
        others   = [
            item for item in items
            if not isinstance(item, SegmentItem | FreeNodeItem)
        ]
        cmd_cls = CmdRotateCW if clockwise else CmdRotateCCW
        if pos is None:
            if segments:
                raise ValueError("A wire can only be rotated about a point")
            if not others:
                return
            # An item turns about its own origin. A wire on a pin that moves
            # is left where it is, detached, as Move leaves it. A pin at the
            # origin (a port's) stays put, and so does its wire.
            moving = [
                node for item in others for node in _fixedNodes(item)
                if node.scenePos() != item.mapToScene(item.transformOriginPoint())
            ]
            with maybeUndoMacro(host.undo_stack, "editRotate", undoable):
                for node in moving:
                    host.detachFixedNode(node, undoable)
                cmdExec(host, cmd_cls(host, others, pos), undoable)
            return
        if not segments and not others:
            return
        pivot = pos

        def turned(point : QPointF) -> QPointF:
            offset = point - pivot
            return pivot + QPointF(
                cmd_cls._SIGN_X * offset.y(), cmd_cls._SIGN_Y * offset.x()
            )

        lines  = [segment.sceneLine() for segment in segments]
        before = set(host.netlist.segments())
        with maybeUndoMacro(host.undo_stack, "editRotate", undoable):
            if segments:
                host.editDelete(segments, undoable=undoable)
            for item in others:
                for node in _fixedNodes(item):
                    host.detachFixedNode(node, undoable)
            if others:
                cmdExec(host, cmd_cls(host, others, pos), undoable)
            for line in lines:
                host.addSegment(turned(line.p1()), turned(line.p2()), undoable)
        # The redrawn wires are new items: select them, so that the same
        # selection can be turned again.
        if segments:
            for segment in host.netlist.segments():
                if segment not in before:
                    segment.setSelected(True)

    @checked
    def editCut(
        self     : Self,
        pos      : QPointF | None = None,  # None => QPointF(0, 0)
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        pos = pos or QPointF(0, 0)
        items = host._selectedTopItems()
        if items:
            host.copy(items, pos)
            # delete as Delete does, so the netlist follows the diagram
            host.editDelete(cast(list[QGraphicsItem], items), undoable)
        else:
            logger().warning("No items selected to cut")

    @checked
    def editCopy(
        self : Self,
        pos  : QPointF | None = None
    ) -> None:
        host = asDiagramScene(self)
        pos = pos or QPointF(0, 0)
        items = host._selectedTopItems()
        if items:
            host.copy(items, pos)
        else:
            logger().warning("No items selected to copy")

    @checked
    def editPaste(
        self     : Self,
        pos      : QPointF | None = None,
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        pos = pos or QPointF(0, 0)

        def fromXmlItem(
            xr       : QXmlStreamReader,
            undoable : bool,
            item_cls : type[XmlProtocol]
        ) -> None:
            if item_cls == SegmentItem:
                attrs = xr.attributes()
                x1 = attrs.value("X1")
                if x1:
                    p1 = QPointF(float(x1), float(attrs.value("Y1")))
                    p2 = QPointF(float(attrs.value("X2")), float(attrs.value("Y2")))
                    host.addSegment(p1, p2, undoable=undoable)
                else:
                    logger().warning("Segment missing X1/Y1/X2/Y2 attributes")
            else:
                if not isinstance(item := item_cls.fromXml(xr), QGraphicsItem):
                    raise TypeError("Bad item")
                host.addItems(item, undoable)
                if isinstance(item, SymbolInstanceItem):
                    name = item.name()
                    symbol = host.getSymbol(name)
                    if symbol:
                        item.syncFromDefinition(symbol)
                    else:
                        logger().warning(f"Symbol {name} not found")

        xref = {}
        for item_name, item_cls in diagram_scene_xml_items.items():
            xref[item_name] = \
                lambda xr, undoable, cls=item_cls: \
                    (fromXmlItem(xr, undoable, cls), None)[1]
        items, src_pos = host.paste()
        src_pos = src_pos or QPointF(0, 0)

    @checked
    def editDelete(
        self     : Self,
        items    : QGraphicsItem | Sequence[QGraphicsItem] | None = None,
        undoable : bool = False
    ) -> None:
        """Delete selected items from the scene; netlist aware."""
        host = asDiagramScene(self)
        if items is None:
            items = host._selectedTopItems()
            pool  = host._selectedItems()
        elif isinstance(items, QGraphicsItem):
            items = [items]
            pool  = items
        else:
            items = list(items)
            pool  = items
        pins : list[BlockPinItem] = []
        for item in pool:
            if not isinstance(item, BlockPinItem):
                continue
            parent = item.parentItem()
            if isinstance(parent, BlockItem) and parent not in items:
                pins.append(item)
        # filter out items with parents apart from labels
        items = [
            item for item in items
            if item.parentItem() is None or isinstance(item, LabelItem)
        ]
        # check that there is something to do
        if items == [] and pins == []:
            logger().warning("No items to delete")
            return
        with maybeUndoMacro(host.undo_stack, "editDelete", undoable):
            for pin in pins:
                block = pin.parentItem()
                if not isinstance(block, BlockItem):
                    continue
                # Its wires stay, ending on a free node where the pin was.
                host.detachFixedNode(pin.node(), undoable)
                cmdExec(host, CmdDeleteBlockPin(block, pin), undoable)
            # remove segments (netlist aware)
            for item in items[:]:
                if isinstance(item, SegmentItem):
                    host.removeSegment(item, undoable)
                    items.remove(item)
            # A wire that stays behind ends on a free node where the pin was.
            for item in items:
                for node in _fixedNodes(item):
                    host.detachFixedNode(node, undoable)
            # delete remaining items
            if items:
                cmd = CmdDelete(host, items)
                cmdExec(host, cmd, undoable)

    @checked
    def editPortPin(
        self      : Self,
        item      : PortPinMixin,
        name      : str,
        direction : Direction,
        undoable  : bool = False
    ) -> None:
        host = asDiagramScene(self)
        cmd = CmdEditPortPin(host, item, name, direction)
        cmdExec(host, cmd, undoable)

    @checked
    def editPinDot(
        self     : Self,
        item     : PortPinPathItem,
        enable   : bool,
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        cmd = CmdEditPinDot(host, item, enable)
        cmdExec(host, cmd, undoable)

    @checked
    def editPinClk(
        self     : Self,
        item     : SymbolPinItem,
        enable   : bool,
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        cmd = CmdEditPinClk(host, item, enable)
        cmdExec(host, cmd, undoable)

    @checked
    def editAssignOrigin(
        self     : Self,
        item     : QGraphicsItem,
        handle   : HandleId,
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        if not isinstance(item, ItemTransformMixin):
            raise TypeError("Bad item")
        cmd = CmdEditOrigin(host, item, handle)
        cmdExec(host, cmd, undoable)

    @checked
    def editPolylineClosed(
        self     : Self,
        polyline : PolylineItem,
        closed   : bool,
        sweep    : float | None,
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        cmd = CmdEditPolylineClosed(host, polyline, closed, sweep)
        cmdExec(host, cmd, undoable)

    @checked
    def editPolySeg(
        self     : Self,
        seg      : PolySegItem,
        sweep    : float | None,
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        cmd = CmdEditPolySeg(host, seg, sweep)
        cmdExec(host, cmd, undoable)

    @checked
    def editText(
        self       : Self,
        item       : TextItem,
        text       : str                 | NoChange = NO_CHANGE,
        block      : bool                | NoChange = NO_CHANGE,
        rotation   : float               | NoChange = NO_CHANGE,
        autoflip   : bool                | NoChange = NO_CHANGE,
        mirror_h   : bool                | NoChange = NO_CHANGE,
        mirror_v   : bool                | NoChange = NO_CHANGE,
        origin     : RectHandleId        | NoChange = NO_CHANGE,
        align_h    : AlignH              | NoChange = NO_CHANGE,
        align_v    : AlignV              | NoChange = NO_CHANGE,
        width      : float               | NoChange = NO_CHANGE,
        height     : float               | NoChange = NO_CHANGE,
        pad_left   : float               | NoChange = NO_CHANGE,
        pad_right  : float               | NoChange = NO_CHANGE,
        pad_top    : float               | NoChange = NO_CHANGE,
        pad_bottom : float               | NoChange = NO_CHANGE,
        color      : QColor       | None | NoChange = NO_CHANGE,
        font       : str          | None | NoChange = NO_CHANGE,
        size       : float        | None | NoChange = NO_CHANGE,
        bold       : bool         | None | NoChange = NO_CHANGE,
        italic     : bool         | None | NoChange = NO_CHANGE,
        underline  : bool         | None | NoChange = NO_CHANGE,
        undoable   : bool                    = False
    ) -> None:
        host = asDiagramScene(self)
        cmd = CmdEditText(
            host, item, text, block,
            rotation, mirror_h, mirror_v, autoflip,
            origin, align_h, align_v, width, height,
            pad_left, pad_right, pad_top, pad_bottom,
            color, font, size, bold, italic, underline
        )
        cmdExec(host, cmd, undoable)

    @checked
    def editAppearance(
        self           : Self,
        items          : QGraphicsItem        | list[QGraphicsItem],
        line_color     : QColor        | None | NoChange = NO_CHANGE,
        line_width     : float         | None | NoChange = NO_CHANGE,
        line_style     : Qt.PenStyle   | None | NoChange = NO_CHANGE,
        fill_color     : QColor        | None | NoChange = NO_CHANGE,
        fill_style     : Qt.BrushStyle | None | NoChange = NO_CHANGE,
        text_color     : QColor        | None | NoChange = NO_CHANGE,
        text_font      : str           | None | NoChange = NO_CHANGE,
        text_size      : float         | None | NoChange = NO_CHANGE,
        text_bold      : bool          | None | NoChange = NO_CHANGE,
        text_italic    : bool          | None | NoChange = NO_CHANGE,
        text_underline : bool          | None | NoChange = NO_CHANGE,
        undoable       : bool = False
    ) -> None:
        host = asDiagramScene(self)
        cmd = CmdEditAppearance(
            host,
            items,
            line_color,
            line_width,
            line_style,
            fill_color,
            fill_style,
            text_color,
            text_font,
            text_size,
            text_bold,
            text_italic,
            text_underline
        )
        cmdExec(host, cmd, undoable)

    @checked
    def editMoveBlockPins(
        self     : Self,
        parent   : BlockItem,
        pins     : list[BlockPinItem],
        after    : dict[BlockPinItem, EdgeLoc],
        before   : dict[BlockPinItem, EdgeLoc],
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        cmd = CmdMoveBlockPins(parent, pins, after, before)
        cmdExec(host, cmd, undoable)
