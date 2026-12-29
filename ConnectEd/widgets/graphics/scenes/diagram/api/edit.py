from __future__ import annotations

from typing          import Self, cast
from collections.abc import Sequence

from PyQt6.QtCore    import Qt, QPointF, QRectF, QSizeF
from PyQt6.QtWidgets import QGraphicsItem
from PyQt6.QtGui     import QColor

from ......app import logger

from ......core.check import checked
from ......core.types import NoChange, NO_CHANGE, AlignH, AlignV, \
                             EdgeLoc, Direction, HandleId, RectHandleId
from ......core.undo  import maybeUndoMacro

from ....items.grip       import GripItem, HandleGripItem
from ....items.polyline   import PolylineItem, PolySegItem
from ....items.text       import TextItem
from ....items.port_pin   import PortPinMixin, PortPinPathItem
from ....items.symbol     import SymbolDefinitionItem
from ....items.symbol_pin import SymbolPinItem
from ....items.edge_pin   import EdgePinItem, edgePinParent
from ....items.label      import LabelItem
from ....items.segment    import SegmentItem
from ....items.node       import NodeItem, FreeNodeItem, fixedNodes
from ....items.mixin      import ItemMixin

from ....items.mixin.move      import ItemMoveMixin
from ....items.mixin.transform import ItemTransformMixin

from ..cmd  import CmdBase, cmdExec, CmdMove, CmdMoveGrip, CmdRotateCW, CmdRotateCCW, \
                   CmdDelete
from ..host import asDiagramScene

from ..cmd.edge_pin import CmdDeleteEdgePin, CmdMoveEdgePins

from ..cmd.edit.pin        import CmdEditPortPin, CmdEditPinDot, CmdEditPinClk
from ..cmd.edit.origin     import CmdEditOrigin
from ..cmd.edit.polyline   import CmdEditPolylineClosed, CmdEditPolySeg
from ..cmd.edit.text       import CmdEditText
from ..cmd.edit.appearance import CmdEditAppearance


def _isPartOfAny(item : QGraphicsItem, items : Sequence[QGraphicsItem]) -> bool:
    """Whether an item is inside one of the others, at any depth."""
    parent = item.parentItem()
    while parent is not None:
        if parent in items:
            return True
        parent = parent.parentItem()
    return False


class DiagramSceneApiEditMixin:

    def _execAndConnect(
        self     : Self,
        cmd      : CmdBase,
        items    : list[QGraphicsItem],
        undoable : bool
    ) -> None:
        """Run a command that moves items, then connect their pins to any
        wires and pins they are now on, and no longer to pins they have left.
        Wires that stretch connect to what they now run over. When undoable, this is one undo step."""
        host = asDiagramScene(self)
        nodes = [node for item in items for node in fixedNodes(item)]
        if not nodes:
            cmdExec(host, cmd, undoable)
            return
        links = host.links(nodes)
        wires = list(dict.fromkeys(
            segment for node in nodes for segment in node.segments()
            if segment not in links
        ))
        with maybeUndoMacro(host.undo_stack, cmd.text(), undoable):
            cmdExec(host, cmd, undoable)
            host.removeBrokenLinks(links, undoable)
            host.connectFixedNodes(nodes, undoable)
            host.connectSegments(wires, undoable)

    @checked
    def canDuplicate(self : Self) -> bool:
        """Whether anything that is selected can be duplicated."""
        host = asDiagramScene(self)
        return bool(host._duplicableItems(host.selectedItems()))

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
        """Move items by an offset. Pins that land on a wire or another pin
        connect to it."""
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
        self._execAndConnect(cmd, filtered_items, undoable)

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
        item = grip.item() if isinstance(grip, HandleGripItem) else None
        self._execAndConnect(cmd, [item] if item is not None else [], undoable)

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
        detached from the pins that move. Pins connect to any wire they land on.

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
                node for item in others for node in fixedNodes(item)
                if node.scenePos() != item.mapToScene(item.transformOriginPoint())
            ]
            with maybeUndoMacro(host.undo_stack, "editRotate", undoable):
                for node in moving:
                    host.detachFixedNode(node, undoable)
                self._execAndConnect(cmd_cls(host, others, pos), others, undoable)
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
                for node in fixedNodes(item):
                    host.detachFixedNode(node, undoable)
            if others:
                self._execAndConnect(cmd_cls(host, others, pos), others, undoable)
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
        items = host._clipboardItems()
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
        items = host._clipboardItems()
        if items:
            host.copy(items, pos)
        else:
            logger().warning("No items selected to copy")

    @checked
    def editDelete(
        self     : Self,
        items    : QGraphicsItem | Sequence[QGraphicsItem] | None = None,
        undoable : bool = False
    ) -> None:
        """Delete selected items from the scene; netlist aware. The outline in
        the symbol editor is left alone, as a symbol must have one."""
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
        items = [item for item in items if not isinstance(item, SymbolDefinitionItem)]
        # Pins of a block, or of the symbol being edited. One whose parent goes
        # too is deleted with it.
        pins = [
            item for item in pool
            if isinstance(item, EdgePinItem)
            and (parent := edgePinParent(item)) is not None
            and parent not in items
        ]
        # An item's labels. One whose item goes too is deleted with it.
        labels = [
            item for item in items
            if isinstance(item, LabelItem) and item.owner() is not None
            and not _isPartOfAny(item, [*items, *pins])
        ]
        # Filter out items with parents, and free nodes: a junction dot belongs
        # to its wires, and goes when they do.
        items = [
            item for item in items
            if item.parentItem() is None and not isinstance(item, FreeNodeItem)
        ]
        # check that there is something to do
        if items == [] and pins == [] and labels == []:
            logger().warning("No items to delete")
            return
        with maybeUndoMacro(host.undo_stack, "editDelete", undoable):
            for label in labels:
                if (owner := label.owner()) is not None:
                    host.delLabel(owner, label, undoable)
            for pin in pins:
                if (parent := edgePinParent(pin)) is None:
                    continue
                # Its wires stay, ending on a free node where the pin was.
                host.detachFixedNode(pin.node(), undoable)
                cmdExec(host, CmdDeleteEdgePin(parent, pin), undoable)
            # remove segments (netlist aware)
            ends : list[NodeItem] = []
            for item in items[:]:
                if isinstance(item, SegmentItem):
                    ends += [n for n in (item.node1(), item.node2()) if n is not None]
                    host.removeSegment(item, undoable)
                    items.remove(item)
            # What was a junction may now only break up a straight wire.
            host.cullRedundantNodes(ends, undoable)
            # A wire that stays behind ends on a free node where the pin was.
            for item in items:
                for node in fixedNodes(item):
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
    def itemsOutside(self : Self, size : QSizeF) -> int:
        """How many items would be at least partly off a sheet of this size."""
        host  = asDiagramScene(self)
        sheet = QRectF(host._sheet_rect.topLeft(), size)
        return sum(
            not sheet.contains(item.sceneBoundingRect())
            for item in host._topItems(host.items())
            if not isinstance(item, FreeNodeItem)
        )

    @checked
    def editSheet(
        self     : Self,
        name     : str,
        size     : QSizeF,
        undoable : bool = False
    ) -> None:
        """Change the sheet to one of this name and size, keeping its top left
        corner and all items where they are."""
        host    = asDiagramScene(self)
        changes = {
            property : value for property, value in (
                (host.properties["Sheet Name"]  , name),
                (host.properties["Sheet Width"] , size.width()),
                (host.properties["Sheet Height"], size.height())
            ) if property.value() != value
        }
        if not changes:
            return
        with maybeUndoMacro(host.undo_stack, "editSheet", undoable):
            for property, value in changes.items():
                host.editProperty(host, property, value=value, undoable=undoable)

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
    def editMoveEdgePins(
        self     : Self,
        after    : dict[EdgePinItem, EdgeLoc],
        before   : dict[EdgePinItem, EdgeLoc],
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        cmd = CmdMoveEdgePins(after, before)
        cmdExec(host, cmd, undoable)
