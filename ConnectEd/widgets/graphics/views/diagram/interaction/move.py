from __future__ import annotations

from typing            import Self, Any
from typing_extensions import override
from collections.abc   import Sequence

from PyQt6.QtCore    import QPointF, QLineF, QRectF
from PyQt6.QtWidgets import QGraphicsItem
from PyQt6.QtGui     import QUndoCommand, QUndoStack, QPainterPath, \
                            QPainterPathStroker

from ......core.check import checked
from ......core.defs  import PITCH
from ......core.types import Axis, Polarity, EdgeLoc
from ......core.undo  import undoMacro

from ....items.grip      import GripItem
from ....items.port_pin  import PortPinMixin
from ....items.node      import NodeItem, FreeNodeItem, FixedNodeItem, samePos
from ....items.segment   import SegmentItem
from ....items.tap       import TapItem
from ....items.port      import PortItem
from ....items.gate      import GateItem
from ....items.block     import BlockItem
from ....items.edge_pin  import EdgePinItem, EdgePinParentItem
from ....items.symbol    import SymbolInstanceItem
from ....items.net_label import NetLabelItem
from ....items.rubber    import RubberItem, RubberJogItem, RubberLinkItem, \
                                rubbersTouch
from ....scenes.diagram  import DiagramScene

from ....views.diagram.interaction import PreviewStateMixin
from ....items.mixin.move          import ItemMoveMixin
from ....items.mixin.edge_loc      import ItemEdgeLocChildMixin

from ....scenes.diagram.cmd.conn   import CmdDetachSegmentNode
from ....scenes.diagram.cmd.rubber import (
    CmdMovePreviewRubberTee,
    CmdMovePreviewRubberCorner,
    CmdMovePreviewRubberJog,
    CmdMovePreviewRubberLink
)

from .                             import DiagramInteraction, DiagramItemInteraction, \
              DiagramItemsInteraction, MoveItemMixin

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...diagram import DiagramView


MIN_JOG = 2  # pixels


def _staircaseReverse(
    axis   : Axis,
    inline : Polarity,
    across : Polarity,
) -> bool:
    """
    True when lane indices should run opposite to ascending across-center order.

    For horizontal jogs (inline along X), wires that bend downward need the
    upper static endpoint on the outer lane; wires bending upward need it on the
    inner lane. Vertical jogs mirror the same rule on Y.
    """
    return (axis == Axis.H) == (inline == across)


def _staticInline(jog : RubberJogItem) -> float:
    """Inline coordinate of the jog's fixed end."""
    lo, hi = jog.inlineSpan()
    return lo if jog.inlinePolarity() == Polarity.POS else hi


def _jogsShareCorridor(j1 : RubberJogItem, j2 : RubberJogItem) -> bool:
    """Same axis, direction, and static-end column."""
    if j1.axis() != j2.axis() or j1.axis() is None:
        return False
    if j1.inlinePolarity() != j2.inlinePolarity():
        return False
    return abs(_staticInline(j1) - _staticInline(j2)) <= 2 * PITCH


def _jogsShareStaircase(j1 : RubberJogItem, j2 : RubberJogItem) -> bool:
    """
    True when two jogs in one corridor run in parallel and need separated
    lanes even if their preview bounds do not yet intersect.
    """
    if not _jogsShareCorridor(j1, j2):
        return False
    s1 = j1.inlineSpan()
    s2 = j2.inlineSpan()
    return s1[0] < s2[1] and s2[0] < s1[1]


def _clampJogLane(jog : RubberJogItem, lane : float) -> float:
    """Keep a lane inside the jog's inline span, one grid clear of each end."""
    lo, hi = jog.inlineSpan()
    if hi - lo <= 2 * PITCH:
        return (lo + hi) / 2
    return min(max(lane, lo + PITCH), hi - PITCH)


def _detachByNode(
    scene : DiagramScene,
    wires : list[tuple[SegmentItem, FixedNodeItem]],
) -> list[FreeNodeItem]:
    """Detach wires from the pins that leave them. The wires of one pin stay
    connected to each other, on the free node that is returned for it."""
    by_node : dict[FixedNodeItem, list[SegmentItem]] = {}
    for segment, node in wires:
        by_node.setdefault(node, []).append(segment)
    free_nodes = [
        scene.detachSegmentsNode(segments, node, undoable=True)
        for node, segments in by_node.items()
    ]
    return [node for node in free_nodes if node is not None]


class RubberPreviewMixin:
    """
    Preview undo stack and rubber-band items.
    Host sets ``_scene`` before calling ``initRubber``.
    """

    _undo_stack   : QUndoStack
    _scene        : DiagramScene
    _rubbers      : list[RubberItem]
    _rubber_jogs  : list[RubberJogItem]
    _rubber_segs  : list[SegmentItem]
    _link_statics : list[NodeItem]  # pins that others were on, and left

    @checked
    def initRubber(self : Self) -> None:
        self._undo_stack  = QUndoStack()
        self._rubbers     = []
        self._rubber_jogs = []
        self._rubber_segs = []
        self._link_statics = []

    @checked
    def _rubber(
        self              : Self,
        segment_or_static : SegmentItem | NodeItem,
        mobile            : NodeItem,
        axis              : Axis        | None = None
    ) -> None:
        """
        Replace a segment with rubber, or add rubber between 2 nodes.
        """
        def _recordRubberSeg(segment : SegmentItem) -> None:
            if segment not in self._rubber_segs:
                self._rubber_segs.append(segment)

        if isinstance(segment_or_static, SegmentItem):
            segment = segment_or_static
            if isinstance(static := segment.otherNode(mobile), FreeNodeItem):
                # TODO: should never get here with degree == 1, but handle it anyway
                if static.degree() == 2:
                    s1, s2 = static.segments()
                    segment2 = s1 if s2 is segment else s2
                    cmd = CmdMovePreviewRubberCorner(segment, segment2, mobile)
                    if self._pushPreview(cmd):
                        self._rubbers.append(cmd.rubber())
                        _recordRubberSeg(segment)
                        _recordRubberSeg(segment2)
                else:
                    cmd = CmdMovePreviewRubberTee(segment, mobile)
                    if self._pushPreview(cmd):
                        self._rubbers.append(cmd.rubber())
                        _recordRubberSeg(segment)
            else:
                cmd = CmdMovePreviewRubberJog(segment, mobile)
                if self._pushPreview(cmd):
                    rubber = cmd.rubber()
                    self._rubbers.append(rubber)
                    self._rubber_jogs.append(rubber)
                    _recordRubberSeg(segment)
        elif isinstance(segment_or_static, NodeItem):
            cmd = CmdMovePreviewRubberJog(segment_or_static, mobile, axis)
            if self._pushPreview(cmd):
                self._rubbers.append(cmd.rubber())
                self._rubber_jogs.append(cmd.rubber())

    @checked
    def _rubberLink(self : Self, link : SegmentItem, mobile : NodeItem) -> None:
        """Replace the link between two pins with rubber."""
        cmd = CmdMovePreviewRubberLink(self._scene, link, mobile)
        rubber = cmd.rubber()
        self._rubber_segs.append(link)
        self._link_statics.append(rubber.static())
        # of several pins on each other, one pair is enough to join the rest
        spare = any(
            isinstance(jog, RubberLinkItem) and samePos(jog.static(), rubber.static())
            for jog in self._rubber_jogs
        )
        self._pushPreview(cmd)
        if rubber.hasWay() and not spare:
            self._rubbers.append(rubber)
            self._rubber_jogs.append(rubber)

    def _connectLeft(self : Self) -> None:
        for node in self._link_statics:
            if isinstance(node, FixedNodeItem):
                self._scene.connectFixedNode(node, undoable=True)

    def _breakLinks(self : Self) -> None:
        """Break the links that cannot be drawn without joining another net."""
        links = [jog for jog in self._rubber_jogs if isinstance(jog, RubberLinkItem)]
        for link in links:
            link.setBroken(not link.fits())
        broken = [
            link for link in links
            if any(other is not link and rubbersTouch(link, other) for other in self._rubbers)
            or self._crossesNet(link)
        ]
        for link in broken:
            link.setBroken(True)

    def _crossesNet(self : Self, link : RubberLinkItem) -> bool:
        """Whether a link would run over a node, or bend on a wire."""
        lines = link.geometry()
        for index, line in enumerate(lines):
            path = QPainterPath(line.p1())
            path.lineTo(line.p2())
            stroker = QPainterPathStroker()
            stroker.setWidth(1.0)
            for item in self._scene.items(stroker.createStroke(path)):
                if isinstance(item, NodeItem) and not link.endsOn(item):
                    return True
            if index and any(
                isinstance(item, SegmentItem) for item in self._scene.items(line.p1())
            ):
                return True
        return False

    def _pushPreview(self : Self, cmd : QUndoCommand) -> bool:
        """Push a preview command; skip one that gave up in its constructor."""
        if cmd.isObsolete():
            return False
        self._undo_stack.push(cmd)
        return True

    @checked
    def _detachSegmentNode(
        self    : Self,
        segment : SegmentItem,
        node    : NodeItem
    ) -> FreeNodeItem:
        """Detach segment from the specified node."""
        cmd = CmdDetachSegmentNode(self._scene, segment, node)
        self._undo_stack.push(cmd)
        return cmd.freeNode()

    def _updateJogs(self : Self) -> None:
        """
        Update rubber jogs to avoid shorts after mobile nodes have moved.
        """
        if not self._rubber_jogs:
            return

        jog_rects : dict[RubberJogItem, QRectF] = {
            jog : jog.sceneSpan()
            for jog in self._rubber_jogs
        }

        groups    : list[list[RubberJogItem]] = []
        processed : set[RubberJogItem] = set()
        jog_list = list(jog_rects.keys())

        def _conflict(rect1 : QRectF, rect2 : QRectF, axis : Axis) -> bool:
            if rect1.intersects(rect2):
                return True
            if axis == Axis.H:
                if (rect1.top() == rect2.bottom() or rect1.bottom() == rect2.top()) and\
                   rect1.left() < rect2.right() and rect1.right() > rect2.left():
                    return True
            else:
                if (rect1.left() == rect2.right() or rect1.right() == rect2.left()) and\
                   rect1.top() < rect2.bottom() and rect1.bottom() > rect2.top():
                    return True
            return False

        for i, jog1 in enumerate(jog_list):
            if jog1 in processed:
                continue
            rect1 = jog_rects[jog1]
            group : list[RubberJogItem] = [jog1]
            processed.add(jog1)
            for jog2 in jog_list[i + 1 :]:
                if jog2 in processed:
                    continue
                if jog2.axis() != jog1.axis():
                    continue
                if (axis1 := jog1.axis()) is None:
                    continue
                if _jogsShareStaircase(jog1, jog2) \
                or (
                    _jogsShareCorridor(jog1, jog2)
                    and _conflict(rect1, jog_rects[jog2], axis1)
                ):
                    group.append(jog2)
                    processed.add(jog2)
            groups.append(group)

        for group in groups:
            is_isolated = len(group) == 1
            thresh = 2 * PITCH if is_isolated else 3 * PITCH
            to_remove : list[RubberJogItem] = []
            for jog in group:
                if jog.inlineDistance() < thresh:
                    jog.setLane(None)
                    to_remove.append(jog)
            for jog in to_remove:
                group.remove(jog)

        for group in groups:
            if not group:
                continue
            # One jog has nothing to dodge, so it stays on the span midpoint.
            # That midpoint moves as the inline length changes.
            if len(group) == 1:
                jog = group[0]
                jog.setLane(jog.prefLane())
                continue

            group_axis = group[0].axis()
            quad_to_jogs      : dict[tuple[Polarity, Polarity], list[RubberJogItem]] = {}
            jog_across_center : dict[RubberJogItem, float] = {}

            for jog in group:
                q = (jog.inlinePolarity(), jog.acrossPolarity())
                jog_across_center[jog] = jog.acrossCenter()
                quad_to_jogs.setdefault(q, []).append(jog)

            ordered_quads = sorted(
                quad_to_jogs.keys(),
                key=lambda q: (
                    min(jog_across_center[j] for j in quad_to_jogs[q])
                    if quad_to_jogs[q]
                    else 0.0
                ),
            )

            for q in ordered_quads:
                jogs = quad_to_jogs[q]
                jogs.sort(key=lambda j: jog_across_center[j])
                n = len(jogs)
                if n == 1:
                    jogs[0].setLane(jogs[0].prefLane())
                    continue

                reverse = _staircaseReverse(group_axis or Axis.H, q[0], q[1])
                prefs = [j.prefLane() for j in jogs]
                base = sum(prefs) / n
                total_grid_span = (n - 1) * PITCH
                room = min(j.inlineDistance() for j in jogs)
                margin = 2 * PITCH

                if total_grid_span > room - margin:
                    min_p = min(prefs)
                    max_p = max(prefs)
                    step = (max_p - min_p) / (n - 1) if n > 1 and max_p > min_p else 0.0
                    for i, jog in enumerate(jogs):
                        j = (n - 1 - i) if reverse else i
                        jog.setLane(min_p + j * step)
                else:
                    start = round((base - total_grid_span / 2) / PITCH) * PITCH
                    for i, jog in enumerate(jogs):
                        j = (n - 1 - i) if reverse else i
                        jog.setLane(start + j * PITCH)

        for jog in self._rubber_jogs:
            if (lane := jog.lane()) is not None:
                clamped = _clampJogLane(jog, lane)
                if clamped != lane:
                    jog.setLane(clamped)
            jog.updatePath()
        self._breakLinks()


class MoveInteraction(
    RubberPreviewMixin,
    PreviewStateMixin,
    DiagramItemsInteraction,
):
    """
    Full-blown move with rubber band support. Uses private undo stack.

    Sequence:
    - filter out items that have ancestors
    - remove bridge segments from scene, replace with rubber preview items
    - on commit:
      - remove rubber preview items from scene
      - restore original positions
      - restore bridge segments to scene
      - remove all segments and nodes from item set,
          recording all rigid segments for recreation below
      - delete all segments (rigid and rubber)*
      - move items*
      - redraw all segments in new position*
      - create new segments from rubber preview items*

    * = using undoable scene API


    """

    # instance attributes
    _ipos          : QPointF              # initial position
    _pos           : QPointF | None       # last position (filter redundant updates)
    _slide         : bool                 # true => retain connections
    _move_segs     : list[SegmentItem]    # moved segments
    _detached_segs : list[tuple[SegmentItem, FixedNodeItem]]

    @checked
    def __init__(
        self  : Self,
        view  : DiagramView,
        items : QGraphicsItem | Sequence[QGraphicsItem],
        pos   : QPointF,                    # movement origin
        slide : bool = False
    ) -> None:
        if not isinstance(scene := view.scene(), DiagramScene):
            raise TypeError("Bad scene")
        self._view          = view
        self._scene         = scene
        self._ipos          = pos
        self._pos           = pos
        self._slide         = slide
        self.initRubber()
        self._detached_segs = []
        # process items
        if not isinstance(items, Sequence):
            items = [items]
        item_set = set(items)
        filtered_items = []
        def _mobile(node : NodeItem) -> bool:
            """
            Is node a member of, or does it belong to a member of, the item set.
            """
            if isinstance(node, FixedNodeItem):
                pin : PortPinMixin | QGraphicsItem | None = node.parentItem()
                if pin in item_set:
                    return True
                if pin is not None:
                    pin_parent = pin.parentItem()
                    return pin_parent in item_set
            elif isinstance(node, FreeNodeItem):
                return node in item_set
            return False
        for item in item_set:
            # skip nodes (free nodes are handled in segment logic below)
            if isinstance(item, NodeItem):
                continue
            # handle segments
            # include those whose nodes are both in the item set,
            # and those with 1 or 2 static unconnected nodes;
            # rubberize others
            # TODO: include net labels
            elif isinstance(item, SegmentItem):
                node1 = item.node1()
                if node1 is None:
                    raise TypeError("node1 is None")
                node2 = item.node2()
                if node2 is None:
                    raise TypeError("node2 is None")
                mobile1 = _mobile(node1)
                mobile2 = _mobile(node2)
                if mobile1 and mobile2:
                    # mobile segment, mobile nodes
                    filtered_items.append(item)
                    if isinstance(node1, FreeNodeItem):
                        filtered_items.append(node1)
                    if isinstance(node2, FreeNodeItem):
                        filtered_items.append(node2)
                elif mobile1 != mobile2:
                    # mobile segment, 1 mobile node and 1 static node
                    mobile_node, static_node = \
                        (node1, node2) if mobile1 else (node2, node1)
                    if static_node.degree() == 1:
                        # special case: unconnected end
                        filtered_items.append(item)
                        filtered_items.append(static_node)
                    elif slide:
                        self._rubber(item, mobile_node)
                        if isinstance(mobile_node, FreeNodeItem):
                            filtered_items.append(mobile_node)
                    else:
                        filtered_items.append(item)
                        free_node = self._detachSegmentNode(item, static_node)
                        filtered_items.append(free_node)
                else:
                    # mobile segment, 2 static nodes
                    filtered_items.append(item)
                    for node in (node1, node2):
                        other = self._slideSegment(item, node) if slide else None
                        if isinstance(node, FreeNodeItem) and node.degree() == 1:
                            filtered_items.append(node)
                        elif other is not None:
                            # junction slides; the perpendicular wire changes length
                            filtered_items.append(node)
                            self._rubber(other, node)
                        else:
                            free_node = self._detachSegmentNode(item, node)
                            filtered_items.append(free_node)
                            if slide:
                                self._rubber(node, free_node)
            # handle items with fixed nodes (taps, ports, pins):
            #  look for and rubberize connected segments not in item set
            # TODO: include net labels
            elif isinstance(
                item,
                TapItem | PortItem | GateItem | BlockItem | SymbolInstanceItem
            ):
                def _processFixedNode(node : FixedNodeItem) -> None:
                    for seg in list(node.segments()):
                        if seg in item_set:
                            continue
                        if seg.isLink():
                            # a link stays as it is if both of its pins move
                            if (pin := seg.otherNode(node)) and _mobile(pin):
                                continue
                            if self._slide:
                                self._rubberLink(seg, node)
                                continue
                            self._detachSegmentNode(seg, node)
                            self._detached_segs.append((seg, node))
                            continue
                        if seg.isOrthogonal() and self._slide:
                            self._rubber(seg, node)
                        else:
                            self._detachSegmentNode(seg, node)
                            self._detached_segs.append((seg, node))
                filtered_items.append(item)
                if isinstance(item, TapItem):
                    _processFixedNode(item.majorNode())
                    _processFixedNode(item.minorNode())
                elif isinstance(item, PortItem):
                    _processFixedNode(item.node())
                else:
                    for child in item.childItems():
                        if isinstance(child, PortPinMixin):  # pin
                            node = child.node()
                            _processFixedNode(node)
            # filter out items with ancestors in the items list
            else:
                parent = item.parentItem()
                while parent is not None:
                    if parent in item_set:
                        break
                    parent = parent.parentItem()
                else:
                    if isinstance(item, ItemEdgeLocChildMixin):
                        continue  # positioned by setLoc, not pos/setPos
                    if isinstance(item, ItemMoveMixin) and item.movable():
                        filtered_items.append(item)
        # deduplicate items
        seen         : set[QGraphicsItem] = set()
        unique_items : list[QGraphicsItem] = []
        for item in filtered_items:
            if item not in seen:
                seen.add(item)
                unique_items.append(item)
        filtered_items = unique_items
        # complete interaction initialization
        super().__init__(view, filtered_items)
        # save initial positions
        self._previewSave()
        self._deferNetLabels(True)

    @override
    def valid(self : Self) -> bool:
        return bool(self._items)

    @checked
    def update(self : Self, pos : QPointF) -> None:
        if self._pos is None:
            raise RuntimeError("Initial position not set")
        if pos == self._pos:
            return  # filter redundant updates#
        self._moveBy(pos - self._pos)
        self._updateJogs()
        self._pos = pos

    @checked
    def _deferNetLabels(self : Self, deferred : bool) -> None:
        for item in self._items:
            if isinstance(item, NetLabelItem):
                item._defer = deferred

    @checked
    def _cancel(self : Self) -> None:
        # revert movement
        self._previewRestore()
        self._deferNetLabels(False)
        # undo rubber replacements/additions and segment floatations
        self._undo_stack.setIndex(0)

    @checked
    def _commit(self : Self, pos : QPointF) -> bool:
        # get final offset
        offset = pos - self._ipos
        if offset == QPointF(0, 0):
            self._cancel()
            return True  # no change so skip command push
        # Capture jog geometry at the drop. Cancel puts nodes back and would
        # otherwise rebuild these lines at the original positions.
        rubber_lines = [
            line for rubber in self._rubbers for line in rubber.geometry()
        ]
        # revert preview movement, undo rubber/float operations
        self._cancel()
        # for segments to be moved (not rubberized):
        # - record line geometry for later recreation after applying offset
        # - record instances for later deletion
        # - remove from item set along with any free nodes
        items = list(self._items)  # local copy
        segments_to_recreate : list[QLineF] = []
        segments_to_delete   : list[SegmentItem] = []
        for item in list(items):  # iterate over copy of copy (b/c mutation)
            if isinstance(item, SegmentItem):
                segments_to_recreate.append(item.sceneLine())
                segments_to_delete.append(item)
                node1 = item.node1()
                node2 = item.node2()
                items.remove(item)
                if isinstance(node1, FreeNodeItem) and node1 in items:
                    items.remove(node1)
                if isinstance(node2, FreeNodeItem) and node2 in items:
                    items.remove(node2)
        with undoMacro(self._scene.undo_stack, "editMove"):
            free_nodes = _detachByNode(self._scene, self._detached_segs)
            # delete segments (those being moved, and those that were rubberized)
            if segments_to_delete:
                self._scene.editDelete(segments_to_delete, undoable=True)
            if self._rubber_segs:
                self._scene.editDelete(self._rubber_segs, undoable=True)
            # move remaining items
            if items:
                self._scene.editMove(items, offset, self._slide, undoable=True)
            # recreate moved segments in their new positions
            for segment_line in segments_to_recreate:
                p1 = segment_line.p1() + offset
                p2 = segment_line.p2() + offset
                self._scene.addSegment(p1, p2, undoable=True)
            # materialize segments from rubber captured at the drop
            for line in rubber_lines:
                self._scene.addSegment(line.p1(), line.p2(), undoable=True)
            # a wire that was left behind is now on the pin that was there too
            self._connectLeft()
            self._scene.cullRedundantNodes(free_nodes, undoable=True)
        return True

    @checked
    def _complete(self : Self, pos : QPointF) -> None:
        self.commit(pos)

    @checked
    def _moveBy(self : Self, offset : QPointF) -> None:
        """
        Move all items by the specified offset.
        """
        for item in self._items:
            if isinstance(item, SegmentItem):
                continue  # geometry follows endpoint nodes via onGeometryChanged
            # not setPos, which is in the parent's own directions
            item.moveBy(offset.x(), offset.y())

    def _previewTargets(self : Self) -> list[Any]:
        return [
            item for item in self._items
            if not isinstance(item, SegmentItem)
        ]

    def _previewSaveTarget(self : Self, target : QGraphicsItem) -> QPointF:
        return target.pos()

    @checked
    def _previewRestoreTarget(
        self   : Self,
        target : QGraphicsItem,
        state  : QPointF
    ) -> None:
        target.setPos(state)

    def _slideSegment(
        self    : Self,
        segment : SegmentItem,
        node    : NodeItem,
    ) -> SegmentItem | None:
        """
        The other wire at a degree-2 free node, when it is perpendicular to
        ``segment`` and can absorb a slide by changing length.
        """
        if not isinstance(node, FreeNodeItem) or node.degree() != 2:
            return None
        if not segment.isOrthogonal():
            return None
        axis = segment.axis()
        others = [s for s in node.segments() if s is not segment]
        if len(others) != 1:
            return None
        other = others[0]
        if not other.isOrthogonal() or other.axis() == axis:
            return None
        return other


class MoveEdgePinsInteraction(
    RubberPreviewMixin,
    PreviewStateMixin,
    DiagramInteraction,
):
    """Move pins round the outline of a block, or of the symbol being edited.
    A symbol has no wires, so nothing there is slid or connected."""

    # instance attributes
    _parent   : EdgePinParentItem
    _pins     : list[EdgePinItem]  # first item is primary pin
    _slide    : bool                # true => retain connections
    _vacated  : list[tuple[SegmentItem, FixedNodeItem]]
    _loc_snap : EdgeLoc | None
    _corner   : int     | None

    @checked
    def __init__(
        self   : Self,
        view   : DiagramView,
        parent : EdgePinParentItem,
        pins   : list[EdgePinItem],
        slide  : bool = True
    ) -> None:
        super().__init__(view)
        self._parent   = parent
        self._pins     = pins
        self._slide    = slide and isinstance(parent, BlockItem)
        self._vacated  = []
        self._loc_snap = None
        self._corner   = None
        self.initRubber()
        mobile = {pin.node() for pin in self._pins}
        for pin in self._pins:
            node = pin.node()
            for seg in list(node.segments()):
                other = seg.otherNode(node)
                if other in mobile:
                    continue  # both ends are moving pins; the wire follows
                if slide and seg.isLink():
                    self._rubberLink(seg, node)
                elif slide and seg.isOrthogonal():
                    self._rubber(seg, node)
                else:
                    self._detachSegmentNode(seg, node)
                    if not slide:
                        self._vacated.append((seg, node))
        self._previewSave()

    def valid(self : Self) -> bool:
        return \
            self._parent is not None and \
            hasattr(self, "_pins") and \
            len(self._pins) > 0

    def update(self : Self, pos : QPointF, snap : QPointF | None = None) -> None:
        pos_snap = self._scene._snap(pos, snap) if snap is not None else pos
        primary = self._pins[0]
        loc_old = primary.loc()
        loc_new = self._parent.pos2loc(pos)
        loc_new_snap = self._parent.pos2loc(pos_snap)
        offset = self._parent.locDelta(loc_old, loc_new_snap)
        snap_pressure = self._parent.locDelta(loc_new, loc_new_snap)
        corner = +1 if snap_pressure > 0 else -1 if snap_pressure < 0 else 0
        if loc_new_snap == self._loc_snap and corner == self._corner:
            return  # filter redundant updates
        self._pins[0].setLoc(loc_new_snap)
        for pin in self._pins[1:]:
            pin.setLoc(self._parent.locOffset(pin.loc(), offset, corner))
        if self._slide:
            self._updateJogs()
        self._loc_snap = loc_new_snap
        self._corner = corner

    @checked
    def _commit(self : Self, pos : QPointF, snap : QPointF | None = None) -> bool:
        self.update(pos, snap)
        after  = {p: p.loc() for p in self._pins}
        before = {p: self._preview_state[p] for p in self._pins}
        if after == before:
            self._cancel()
            return True  # no change so skip command push
        if not self._slide:
            vacated = list(self._vacated)
            self._previewRestore()
            self._undo_stack.setIndex(0)
            with undoMacro(self._scene.undo_stack, "editMoveEdgePins"):
                free_nodes = _detachByNode(self._scene, vacated)
                self._scene.editMoveEdgePins(after, before, undoable=True)
                if isinstance(self._parent, BlockItem):
                    for pin in self._pins:
                        self._scene.connectFixedNode(pin.node(), undoable=True)
                self._scene.cullRedundantNodes(free_nodes, undoable=True)
            return True
        rubber_lines = [
            line for rubber in self._rubbers for line in rubber.geometry()
        ]
        rubber_segs = list(self._rubber_segs)
        mobile = {pin.node() for pin in self._pins}
        self._previewRestore()
        self._undo_stack.setIndex(0)
        with undoMacro(self._scene.undo_stack, "editMoveEdgePins"):
            if rubber_segs:
                self._scene.editDelete(rubber_segs, undoable=True)
            for pin in self._pins:
                node = pin.node()
                self._scene.detachSegmentsNode([
                    seg for seg in node.segments()
                    if seg.otherNode(node) not in mobile
                ], node, undoable=True)
            self._scene.editMoveEdgePins(after, before, undoable=True)
            for line in rubber_lines:
                self._scene.addSegment(line.p1(), line.p2(), undoable=True)
            for pin in self._pins:
                self._scene.connectFixedNode(pin.node(), undoable=True)
            self._connectLeft()
        return True

    def _cancel(self : Self) -> None:
        self._previewRestore()
        self._undo_stack.setIndex(0)

    def _previewTargets(self : Self) -> list[EdgePinItem]:
        return self._pins

    def _previewSaveTarget(self : Self, target : EdgePinItem) -> EdgeLoc:
        return target.loc()

    def _previewRestoreTarget(
        self   : Self,
        target : EdgePinItem,
        state  : EdgeLoc
    ) -> None:
        target.setLoc(state)

    @override
    def _previewDidRestore(self : Self) -> None:
        self._loc_snap = None
        self._corner   = None


class MoveGripInteraction(
    MoveItemMixin[GripItem],           # update, _moveBy, _previewSave, _previewRestore
    DiagramItemInteraction[GripItem],  # _view, _scene, _item, valid
):
    @checked
    def __init__(
        self : Self,
        view : DiagramView,
        grip : GripItem,
        pos  : QPointF
    ) -> None:
        super().__init__(view, grip)
        self._cpos  = self._ipos = pos
        self._previewSave()  # record initial positions

    @override
    @checked
    def update(self : Self, pos : QPointF) -> None:
        """Apply the offset from the press point, so a clip stays with the mouse."""
        if pos == self._cpos:
            return
        self._previewRestore()
        self._moveBy(pos - self._ipos)
        self._cpos = pos

    @checked
    def _commit(self : Self, pos : QPointF) -> bool:
        self._previewRestore()  # restore initial positions
        # apply final offset
        self._scene.editMoveGrip(self._item, pos - self._ipos, undoable=True)
        return True

    def _cancel(self : Self) -> None:
        self._previewRestore()  # restore initial positions
