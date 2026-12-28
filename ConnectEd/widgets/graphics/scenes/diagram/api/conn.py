from __future__ import annotations

from typing          import Self
from collections.abc import Sequence
from math            import isclose

from PyQt6.QtCore import Qt, QPointF, QLineF
from PyQt6.QtGui  import QPainterPath, QPainterPathStroker

from ......core.check import checked
from ......core.undo  import maybeUndoMacro

from ....items.node    import NodeItem, FreeNodeItem, FixedNodeItem, samePos
from ....items.segment import SegmentItem

from ..cmd  import cmdExec
from ..host import asDiagramScene

from ..cmd.conn        import (
    CmdAddFreeNode, CmdRemoveFreeNode,
    CmdReplaceSegmentNode, CmdDetachSegmentNode,
    CmdAddSegment, CmdRemoveSegment,
    CmdSplitSegment, CmdUnsplitSegment
)


class DiagramSceneApiConnMixin:
    """Connectivity API."""

    @checked
    def addFreeNode(
        self     : Self,
        pos      : QPointF,
        undoable : bool = False
    ) -> FreeNodeItem:
        """
        Add a free node to the scene (graphics only until wired).
        Split any crossing segment(s) and merge their net(s).
        """
        # create free node
        host = asDiagramScene(self)
        cmd = CmdAddFreeNode(host, pos)
        cmdExec(host, cmd, undoable)
        node = cmd.node()
        # split crossing segments at new node, joining nets as required
        items = host.items(pos)
        for seg in [item for item in items if isinstance(item, SegmentItem)]:
            cmdExec(host, CmdSplitSegment(host, seg, node), undoable)
        # done
        return node

    @checked
    def removeFreeNode(
        self     : Self,
        node     : FreeNodeItem,
        undoable : bool = False
    ) -> None:
        """Remove an orphan free node from the scene (graphics only)."""
        host = asDiagramScene(self)
        cmd = CmdRemoveFreeNode(host, node)
        cmdExec(host, cmd, undoable)

    @checked
    def replaceSegmentNode(
        self     : Self,
        segment  : SegmentItem,
        node_old : NodeItem,
        node_new : NodeItem,
        undoable : bool = False
    ) -> None:
        """
        Replace one node with another. Typically used for free/non swaps.
        """
        host = asDiagramScene(self)
        cmd = CmdReplaceSegmentNode(host, segment, node_old, node_new)
        cmdExec(host, cmd, undoable)

    @checked
    def detachSegmentNode(
        self     : Self,
        segment  : SegmentItem,
        node     : FixedNodeItem,
        undoable : bool = False
    ) -> FreeNodeItem:
        """Detach segment from fixed node, connect to new free node."""
        host = asDiagramScene(self)
        cmd = CmdDetachSegmentNode(host, segment, node)
        cmdExec(host, cmd, undoable)
        return cmd.freeNode()

    @checked
    def detachSegmentsNode(
        self     : Self,
        segments : list[SegmentItem],
        node     : FixedNodeItem,
        undoable : bool = False
    ) -> FreeNodeItem | None:
        """Detach segments from a fixed node, and connect them all to one new
        free node, so that they stay connected to each other. If one is a link
        to another pin there, it goes, and that pin takes the wires instead."""
        host = asDiagramScene(self)
        links    = [segment for segment in segments if segment.isLink()]
        segments = [segment for segment in segments if segment not in links]
        partners = [link.otherNode(node) for link in links]
        for link in links:
            host.removeSegment(link, undoable)
        if partners and (partner := partners[0]) is not None:
            for segment in segments:
                far = segment.otherNode(node)
                if far is not None and host.netlist.hasSegment(partner, far):
                    host.removeSegment(segment, undoable)
                else:
                    host.replaceSegmentNode(segment, node, partner, undoable)
            return None
        if not segments:
            return None
        free_node = host.detachSegmentNode(segments[0], node, undoable)
        for segment in segments[1:]:
            host.replaceSegmentNode(segment, node, free_node, undoable)
        return free_node

    @checked
    def detachFixedNode(
        self     : Self,
        node     : FixedNodeItem,
        undoable : bool = False
    ) -> None:
        """Detach every segment from a fixed node. The segments stay connected
        to each other. Two that make a straight line become one."""
        host = asDiagramScene(self)
        free_node = host.detachSegmentsNode(list(node.segments()), node, undoable)
        if free_node is not None:
            host.cullRedundantNodes([free_node], undoable)

    @checked
    def links(self : Self, nodes : Sequence[FixedNodeItem]) -> list[SegmentItem]:
        """The links between these pins and any others that they are on."""
        found : list[SegmentItem] = []
        for node in nodes:
            for segment in node.segments():
                if segment.isLink() and segment not in found:
                    found.append(segment)
        return found

    @checked
    def removeBrokenLinks(
        self     : Self,
        links    : list[SegmentItem],
        undoable : bool = False
    ) -> None:
        """Remove those links whose pins no longer touch. To keep one would
        draw a wire that may cross other pins."""
        host = asDiagramScene(self)
        for link in links:
            if link.scene() is host and not link.isLink():
                host.removeSegment(link, undoable)

    @checked
    def _linkPins(
        self     : Self,
        nodes    : Sequence[NodeItem],
        undoable : bool = False
    ) -> None:
        """Connect pins that are all on each other."""
        host = asDiagramScene(self)
        pins = [node for node in nodes if isinstance(node, FixedNodeItem)]
        for index, pin1 in enumerate(pins):
            for pin2 in pins[index + 1:]:
                if not host.netlist.hasSegment(pin1, pin2):
                    cmdExec(host, CmdAddSegment(host, pin1, pin2), undoable)

    @checked
    def cullRedundantNodes(
        self     : Self,
        nodes    : Sequence[NodeItem],
        undoable : bool = False
    ) -> None:
        """Remove those nodes that only break up a straight line."""
        host = asDiagramScene(self)
        for node in nodes:
            if isinstance(node, FreeNodeItem) and node.scene() is host \
            and host.isRedundantNode(node):
                cmdExec(host, CmdUnsplitSegment(host, node), undoable)

    @checked
    def getNode(
        self     : Self,
        pos      : QPointF,         # scene coordinates
        undoable : bool = False
    ) -> NodeItem:
        """
        Get a node if present, add a free node if necessary.
        Useful for adding segments.
        """
        host = asDiagramScene(self)
        items = host.items(pos)
        for item in items:
            if isinstance(item, NodeItem):
                return item
        return host.addFreeNode(pos, undoable)

    @checked
    def isRedundantNode(self : Self, node : NodeItem) -> bool:
        """
        Node is redundant if
        - free
        - parentless (should always be true for free nodes)
        - breaks up a straight line.
        """
        if not isinstance(node, FreeNodeItem) \
        or node.parentItem() is not None \
        or node.degree() != 2:
            return False
        seg1 = node.segments()[0]
        seg2 = node.segments()[1]
        other1 = seg1.otherNode(node)
        other2 = seg2.otherNode(node)
        if other1 is None or other2 is None:
            return False
        p1 = other1.scenePos()
        p2 = other2.scenePos()
        uv1 = QLineF(node.scenePos(), p1).unitVector()
        uv2 = QLineF(node.scenePos(), p2).unitVector()
        dot_product = uv1.dx() * uv2.dx() + uv1.dy() * uv2.dy()
        return isclose(dot_product, -1.0, abs_tol=1e-6)

    @checked
    def connectFixedNode(
        self     : Self,
        node     : FixedNodeItem,
        undoable : bool = False
    ) -> None:
        """
        Connect a fixed node to the wires and pins it is on, e.g. after place,
        paste, clone, move or rotate. It may already have wires of its own: one that
        this makes redundant (it has no length, or lies along the wire that
        the node is now on) is removed.
        """
        host = asDiagramScene(self)
        # get items at node position
        items = host.items(node.scenePos())
        nodes = [item for item in items if isinstance(item, NodeItem)]
        # merge coincident free nodes into this fixed node
        free_nodes = [n for n in nodes if isinstance(n, FreeNodeItem)]
        for free_node in free_nodes:
            for free_segment in list(free_node.segments()):
                far = free_segment.otherNode(free_node)
                if far is node or (far and host.netlist.hasSegment(node, far)):
                    host.removeSegment(free_segment, undoable)
                else:
                    host.replaceSegmentNode(free_segment, free_node, node, undoable)
            if free_node.scene() is not None and free_node.degree() == 0:
                host.removeFreeNode(free_node, undoable)
        # link to other pins here, and drop any wire that one of them also has
        pins = [
            other for other in nodes
            if isinstance(other, FixedNodeItem)
            and other is not node and samePos(other, node)
        ]
        self._linkPins([node, *pins], undoable)
        for own in list(node.segments()):
            far = own.otherNode(node)
            if far is not None and far not in pins \
            and any(host.netlist.hasSegment(pin, far) for pin in pins):
                host.removeSegment(own, undoable)
        # split crossing segments
        crossing_segments = [
            item for item in items
            if isinstance(item, SegmentItem)
            and item.node1() not in nodes
            and item.node2() not in nodes
        ]
        for segment in crossing_segments:
            for own in list(node.segments()):
                if own.otherNode(node) in (segment.node1(), segment.node2()):
                    host.removeSegment(own, undoable)
            cmdExec(host, CmdSplitSegment(host, segment, node), undoable)

    @checked
    def connectFixedNodes(
        self     : Self,
        nodes    : list[FixedNodeItem],
        undoable : bool = False
    ) -> None:
        """Connect a list of fixed nodes."""
        host = asDiagramScene(self)
        for node in nodes:
            host.connectFixedNode(node, undoable)

    @checked
    def addSegment(
        self        : Self,
        p1_or_node1 : QPointF | NodeItem,
        p2_or_node2 : QPointF | NodeItem,
        undoable    : bool = False,
        cull        : bool = True
    ) -> None:
        """
        Create or find node at each endpoint.

        When undoable, everything this does (endpoint nodes, segment splits,
        new segments, culled nodes) is one undo step.

        Without cull, nodes that only break up a straight line are left for the
        caller to remove.
        """
        host = asDiagramScene(self)
        with maybeUndoMacro(host.undo_stack, "addSegment", undoable):
            self._addSegment(p1_or_node1, p2_or_node2, undoable, cull)

    def _nodesOnLine(self : Self, p1 : QPointF, p2 : QPointF) -> list[NodeItem]:
        """The nodes along a line, in no particular order."""
        host = asDiagramScene(self)
        line_path = QPainterPath()
        line_path.moveTo(p1)
        line_path.lineTo(p2)
        stroker = QPainterPathStroker()
        stroker.setWidth(1.0)  # hit tolerance in scene units
        stroker.setCapStyle(Qt.PenCapStyle.FlatCap)  # don't extend beyond endpoints
        return [
            item for item in host.items(stroker.createStroke(line_path))
            if isinstance(item, NodeItem)
        ]

    @checked
    def connectSegments(
        self     : Self,
        segments : Sequence[SegmentItem],
        undoable : bool = False
    ) -> None:
        """Connect wires that have changed shape to any nodes that they now run
        over, as drawing them there would."""
        host = asDiagramScene(self)
        for segment in segments:
            node1, node2 = segment.node1(), segment.node2()
            if segment.scene() is not host or segment.isLink() \
            or node1 is None or node2 is None:
                continue
            line = segment.sceneLine()
            if any(
                not samePos(node, node1) and not samePos(node, node2)
                for node in self._nodesOnLine(line.p1(), line.p2())
            ):
                # drawn again: a free end goes with the wire, a pin stays
                host.removeSegment(segment, undoable)
                host.addSegment(
                    node1 if node1.scene() is host else line.p1(),
                    node2 if node2.scene() is host else line.p2(),
                    undoable
                )
            else:
                host.cullRedundantNodes([node1, node2], undoable)

    def _addSegment(
        self        : Self,
        p1_or_node1 : QPointF | NodeItem,
        p2_or_node2 : QPointF | NodeItem,
        undoable    : bool,
        cull        : bool,
    ) -> None:
        host = asDiagramScene(self)
        # no length: a link between pins, read from a file
        if isinstance(p1_or_node1, QPointF) and p1_or_node1 == p2_or_node2:
            self._linkPins([
                item for item in host.items(p1_or_node1)
                if isinstance(item, FixedNodeItem)
                and (item.scenePos() - p1_or_node1).manhattanLength() < 1e-3
            ], undoable)
            return
        # get/create endpoint vertices/entries
        if isinstance(p1_or_node1, QPointF):
            p1 = p1_or_node1
            node1 = host.getNode(p1_or_node1, undoable)
        else:
            node1 = p1_or_node1
            p1 = node1.scenePos()
        if isinstance(p2_or_node2, QPointF):
            p2 = p2_or_node2
            node2 = host.getNode(p2_or_node2, undoable)
        else:
            node2 = p2_or_node2
            p2 = node2.scenePos()
        # special case: zero length segment
        if p1 == p2 and node1 != node2:
            cmdExec(host, CmdAddSegment(host, node1, node2), undoable)
            return
        nodes = self._nodesOnLine(p1, p2)
        # sort by distance from p1. Of pins that are on each other, one that was
        # asked for goes first.
        nodes.sort(key=lambda v: v is not node1 and v is not node2)
        nodes.sort(key=lambda v: QLineF(p1, v.scenePos()).length())
        # gather the nodes that are on each other
        stacks : list[list[NodeItem]] = []
        for node in nodes:
            stack = next((s for s in stacks if samePos(s[0], node)), None)
            if stack is None:
                stacks.append([node])
            else:
                stack.append(node)
        for stack in stacks:
            self._linkPins(stack, undoable)
        # add segments between all consecutive pairs of vertices
        for stack1, stack2 in zip(stacks[:-1], stacks[1:], strict=True):
            if any(host.netlist.hasSegment(a, b) for a in stack1 for b in stack2):
                continue
            cmdExec(host, CmdAddSegment(host, stack1[0], stack2[0]), undoable)
        # cull redundant nodes (free, childless, degree 2, colinear neighbours).
        # Sweeping post-add catches both endpoints and any intermediate vertex
        # picked up by the stroker hit-test.
        if cull:
            host.cullRedundantNodes(nodes, undoable)

    @checked
    def removeSegment(
        self     : Self,
        seg      : SegmentItem,
        undoable : bool = False,
    ) -> None:
        """Remove a segment, cull orphan free nodes."""
        host = asDiagramScene(self)
        cmdExec(host, CmdRemoveSegment(host, seg), undoable)
