from __future__ import annotations

from typing import Self

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QGraphicsItem

from ......core.check import checked
from ......core.undo  import maybeUndoMacro

from ....items.polyline   import PolylineItem, PolyVtxItem
from ....items.block      import BlockItem
from ....items.block_pin  import BlockPinItem
from ....items.symbol     import SymbolDefinitionItem
from ....items.symbol_pin import SymbolPinItem
from ....items.node       import fixedNodes
from ....items.segment    import SegmentPastePreviewItem

from ..cmd  import cmdExec, CmdAdd
from ..host import asDiagramScene

from ..cmd.polyline   import CmdAddPolyVtx
from ..cmd.block_pin  import CmdAddBlockPin
from ..cmd.symbol_pin import CmdAddSymbolPin


class DiagramSceneApiAddMixin:
    @checked
    def addItems(
        self     : Self,
        items    : QGraphicsItem | list[QGraphicsItem],
        undoable : bool = False
    ) -> None:
        """Add items to the scene. Their pins connect to any wires and pins they
        are on. When undoable, this is one undo step."""
        host = asDiagramScene(self)
        if not isinstance(items, list):
            items = [items]
        cmd = CmdAdd(host, items)
        nodes = [node for item in items for node in fixedNodes(item)]
        if not nodes:
            cmdExec(host, cmd, undoable)
            return
        with maybeUndoMacro(host.undo_stack, cmd.text(), undoable):
            cmdExec(host, cmd, undoable)
            host.connectFixedNodes(nodes, undoable)

    @checked
    def addPasted(
        self     : Self,
        items    : list[QGraphicsItem],
        undoable : bool = False
    ) -> None:
        """Add pasted or duplicated items at their current positions, as one
        undo step. Wire previews become real segments. They are added after
        the other items, so a wire that ends on a pasted pin connects to it."""
        host = asDiagramScene(self)
        wires = [i for i in items if isinstance(i, SegmentPastePreviewItem)]
        others = [i for i in items if not isinstance(i, SegmentPastePreviewItem)]
        with maybeUndoMacro(host.undo_stack, "Paste", undoable):
            if others:
                host.addItems(others, undoable)
            for wire in wires:
                if wire.scene() is host:
                    host.removeItem(wire)
                host.addSegment(wire.p1(), wire.p2(), undoable=undoable)

    @checked
    def addPolyVtx(
        self     : Self,
        polyline : PolylineItem,
        pos      : QPointF,
        sweep    : float | None = None,
        undoable : bool = False
    ) -> PolyVtxItem:
        """Add a vertex to a polyline."""
        host = asDiagramScene(self)
        cmd = CmdAddPolyVtx(polyline, pos, sweep)
        cmdExec(host, cmd, undoable)
        if (vtx := cmd.vtx()) is None:
            raise RuntimeError("Failed to add vertex")
        return vtx

    @checked
    def addBlockPin(
        self     : Self,
        parent   : BlockItem,
        pin      : BlockPinItem,
        undoable : bool = False
    ) -> BlockPinItem:
        """Add a pin to a block, and connect it to any wire or pin it is
        on. When undoable, this is one undo step."""
        host = asDiagramScene(self)
        cmd = CmdAddBlockPin(parent, pin)
        with maybeUndoMacro(host.undo_stack, cmd.text(), undoable):
            cmdExec(host, cmd, undoable)
            host.connectFixedNode(cmd.pin().node(), undoable)
        return cmd.pin()

    @checked
    def addSymbolPin(
        self     : Self,
        parent   : SymbolDefinitionItem,
        pin      : SymbolPinItem,
        undoable : bool = False
    ) -> SymbolPinItem:
        """Add a pin to the symbol being edited. There is nothing to connect
        it to: a symbol has no wires."""
        host = asDiagramScene(self)
        cmdExec(host, CmdAddSymbolPin(parent, pin), undoable)
        return pin
