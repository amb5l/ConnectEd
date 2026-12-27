"""
For movement rubber banding preview only.
"""

from __future__ import annotations

from typing            import Self, Any, overload
from typing_extensions import override

from PyQt6.QtCore    import QLineF, QPointF, QRectF
from PyQt6.QtWidgets import QGraphicsPathItem, QGraphicsItem
from PyQt6.QtGui     import QPainterPath

from ....core.check import checked
from ....core.types import Axis, Polarity

from .segment  import SegmentItem
from .node     import NodeItem, samePos
from .port_pin import PortPinMixin
from .role     import ChromeItem
from .mixin    import ItemNamesMixin

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..scenes.diagram import DiagramScene


class RubberItem(ItemNamesMixin, QGraphicsPathItem):
    """Base class for rubber preview items."""

    @classmethod
    def settingsName(cls : type[Self]) -> str:
        return "rubber"

    _static : NodeItem     # static node
    _mobile : NodeItem     # mobile node
    _axis   : Axis | None  # connected segment axis

    @checked
    def __init__(self : Self) -> None:
        super().__init__()

    def itemChange(
        self   : Self,
        change : QGraphicsItem.GraphicsItemChange,
        value  : Any
    ) -> Any:
        if change == QGraphicsItem.GraphicsItemChange.ItemSceneHasChanged:
            if value is not None:
                self.onSceneChanged(value)
        return super().itemChange(change, value)

    def onSceneChanged(self : Self, scene : DiagramScene | None) -> None:
        if scene is None:
            return
        self.setPen(scene.resources.pen(self.resourcesName()))

    def geometry(self : Self) -> list[QLineF]:
        path = self.path()
        points : list[tuple[float, float]] = [
            (path.elementAt(i).x, path.elementAt(i).y)
            for i in range(path.elementCount())
        ]
        segs : list[QLineF] = []
        for (x0, y0), (x1, y1) in zip(points[:-1], points[1:], strict=False):
            if (x0, y0) == (x1, y1):
                continue
            p0 = self.mapToScene(QPointF(x0, y0))
            p1 = self.mapToScene(QPointF(x1, y1))
            segs.append(QLineF(p0, p1))
        return segs


class RubberTeeItem(ChromeItem, RubberItem):
    """
    For cases where a segment runs between a moving node and a T-junction on
    static perpendicular segments. A crossing is a special case of a T-junction.
    """

    # instance attributes
    _perp_lo   : float  # perpendicular segment lower coordinate
    _perp_hi   : float  # perpendicular segment upper coordinate

    @checked
    def __init__(
        self    : Self,
        segment : SegmentItem,  # segment to be rubberized
        node    : NodeItem      # mobile node at end of segment
    ) -> None:
        # initialise superclass
        super().__init__()
        # sanity
        if (other_node := segment.otherNode(node)) is None:
            raise ValueError("other node is None")
        if (axis := segment.axis()) is None:
            raise ValueError("axis is None")
        # set instance attributes
        self._static = other_node
        self._mobile = node
        # positioning
        junc_node = other_node
        junc_spos = junc_node.scenePos()
        self.setPos(junc_spos)  # this item origin lies on junction
        # build perpendicular segment
        self._axis = axis
        perp_p1 = junc_spos
        perp_p2 = perp_p1
        junc_segs = junc_node.segments()
        for junc_seg in junc_segs:
            if junc_seg is segment:
                continue
            junc_seg_axis = junc_seg.axis()
            if junc_seg_axis is None or junc_seg_axis == axis:
                continue
            if (junc_seg_other_node := junc_seg.otherNode(junc_node)) is None:
                raise ValueError("junc_seg_other_node is None")
            new_p = junc_seg_other_node.scenePos()
            # update perp_p1 or perp_p2
            lx = QLineF(perp_p1, perp_p2).length()  # existing perp path length
            l1 = QLineF(new_p, perp_p2).length()    # length if perp_p1 => new_p
            l2 = QLineF(perp_p1, new_p).length()    # length if perp_p2 => new_p
            if l1 > lx or l2 > lx:
                perp_p1, perp_p2 = \
                    (new_p, perp_p2) if l1 > l2 else (perp_p1, new_p)
        self._perp_seg = QLineF(perp_p1, perp_p2)
        if axis == Axis.H:
            self._perp_lo = min(perp_p1.y(), perp_p2.y())
            self._perp_hi = max(perp_p1.y(), perp_p2.y())
        elif axis == Axis.V:
            self._perp_lo = min(perp_p1.x(), perp_p2.x())
            self._perp_hi = max(perp_p1.x(), perp_p2.x())
        # subscribe to node scene position changes
        node.subscribe("scenePos", self, "onGeometryChanged")
        # initialise path
        self.onGeometryChanged()

    @checked
    def onGeometryChanged(self : Self) -> None:
        node_pos = self._mobile.scenePos() - self.pos()
        x        = node_pos.x()
        y        = node_pos.y()
        lo       = self._perp_lo
        hi       = self._perp_hi
        path     = QPainterPath()
        if self._axis == Axis.H:
            sy = self._mobile.scenePos().y()
            if sy < lo or sy > hi:
                leader_y = (lo if sy < lo else hi) - self.pos().y()
                path.moveTo(0, leader_y)
                path.lineTo(0, y)
            else:
                path.moveTo(0, y)
            path.lineTo(x, y)
        elif self._axis == Axis.V:
            sx = self._mobile.scenePos().x()
            if sx < lo or sx > hi:
                leader_x = (lo if sx < lo else hi) - self.pos().x()
                path.moveTo(leader_x, 0)
                path.lineTo(x, 0)
            else:
                path.moveTo(x, 0)
            path.lineTo(x, y)
        else:
            path.moveTo(0, 0)
            path.lineTo(x, y)
        self.setPath(path)


class RubberCornerItem(ChromeItem, RubberItem):
    """
    For cases where a segment runs between a moving node and a corner with
    a perpendicular segment.
    """

    @checked
    def __init__(
        self     : Self,
        segment1 : SegmentItem,  # segment 1 to be rubberized
        segment2 : SegmentItem,  # segment 2 to be rubberized
        node     : NodeItem      # mobile node at end of segment 1
    ) -> None:
        # initialise superclass
        super().__init__()
        # positioning
        node_spos = node.scenePos()
        if (corner_node := segment1.otherNode(node)) is None:
            raise ValueError("corner node is None")
        corner_spos = corner_node.scenePos()
        if (origin_node := segment2.otherNode(corner_node)) is None:
            raise ValueError("origin node is None")
        origin_spos = origin_node.scenePos()
        self.setPos(origin_spos)
        # set instance attributes
        self._static = origin_node
        self._mobile = node
        if (axis := segment1.axis()) is None:
            raise ValueError("axis is None")
        self._axis = axis
        # initialise path
        path = QPainterPath()
        path.moveTo(0, 0)
        path.lineTo(corner_spos - origin_spos)
        path.lineTo(node_spos - origin_spos)
        self.setPath(path)
        # subscribe to node scene position changes
        node.subscribe("scenePos", self, "onGeometryChanged")

    def onGeometryChanged(self : Self) -> None:
        # update path
        path = self.path()
        node_spos = self._mobile.scenePos()
        node_pos = node_spos - self.pos()
        x = node_pos.x()
        y = node_pos.y()
        if self._axis == Axis.H:
            path.setElementPositionAt(1, 0, y)
            path.setElementPositionAt(2, x, y)
        else:
            path.setElementPositionAt(1, x, 0)
            path.setElementPositionAt(2, x, y)
        self.setPath(path)


class RubberJogItem(ChromeItem, RubberItem):
    """
    For cases where a segment runs between a moving node and a fixed node.
    Draws a single step from static to mobile node (inline/across/inline).
    Assumes static node does not move for item lifetime.
    """

    # instance attributes
    _pol    : Polarity      # axis direction (+ or -)
    _lane   : float | None  # scene coordinate of jog lane

    @overload
    def __init__(
        self    : Self,
        segment : SegmentItem,
        mobile  : NodeItem,
        axis    : Axis | None = None
    ) -> None:
        ...

    @overload
    def __init__(
        self   : Self,
        static : NodeItem,
        mobile : NodeItem,
        axis   : Axis | None = None
    ) -> None:
        ...

    @checked
    def __init__(  # pyright: ignore[reportInconsistentOverload]
        self              : Self,
        segment_or_static : SegmentItem | NodeItem,
        mobile            : NodeItem,
        axis              : Axis        | None = None
    ) -> None:
        """
        Rubber jog (step) item between a static and mobile node.

        Args:
            segment_or_static: Segment being rubberized or static node.
            mobile:            Mobile node.
        """
        # assumption: nodes are initially colinear on H or V line
        # initialise superclass
        super().__init__()
        # get coordinates
        if isinstance(segment_or_static, SegmentItem):
            segment = segment_or_static
            if (static := segment.otherNode(mobile)) is None:
                raise ValueError("static node is None")
            axis = segment.axis()  # override arg if supplied
            if axis is None:
                raise ValueError("axis is None")
        elif isinstance(segment_or_static, NodeItem):
            static = segment_or_static
        static_spos = static.scenePos()
        sx = static_spos.x()
        sy = static_spos.y()
        mobile_spos = mobile.scenePos()
        mx = mobile_spos.x()
        my = mobile_spos.y()
        # record nodes
        self._static = static
        self._mobile = mobile
        # record axis
        if axis is None:
            axis = Axis.H if sy == my else Axis.V if sx == mx else None
        self._axis = axis
        # record polarity
        if axis == Axis.H:
            pol = Polarity.POS if sx < mx else Polarity.NEG
        elif axis == Axis.V:
            pol = Polarity.POS if sy < my else Polarity.NEG
        else:
            pol = Polarity.POS
        self._pol = pol
        # assign initial jog lane
        lane = (sx + mx) / 2 if axis == Axis.H else (sy + my) / 2
        self._lane = lane
        # initialise position and path
        self.setPos(static_spos)
        self.updatePath()

    @checked
    def axis(self : Self) -> Axis | None:
        return self._axis

    @checked
    def inlinePolarity(self : Self) -> Polarity:
        return self._pol

    @checked
    def acrossPolarity(self : Self) -> Polarity:
        ss = self._static.scenePos()  # not self.scenePos() (self not in scene)
        ms = self._mobile.scenePos()
        d = ms.y() - ss.y() if self._axis == Axis.H else ms.x() - ss.x()
        return Polarity.POS if d >= 0 else Polarity.NEG

    @checked
    def inlineSpan(self : Self) -> tuple[float, float]:
        """Scene-coordinate endpoints of the jog along its inline axis."""
        ss = self._static.scenePos()
        ms = self._mobile.scenePos()
        if self._axis == Axis.H:
            lo, hi = ss.x(), ms.x()
        else:
            lo, hi = ss.y(), ms.y()
        return (min(lo, hi), max(lo, hi))

    @checked
    def inlineDistance(self : Self) -> float:
        """
        Distance from static to mobile node along inline axis.
        """
        ss = self._static.scenePos()
        ms = self._mobile.scenePos()
        a = self._axis
        p = self._pol
        if a == Axis.H:
            return ms.x() - ss.x() if p == Polarity.POS else ss.x() - ms.x()
        elif a == Axis.V:
            return ms.y() - ss.y() if p == Polarity.POS else ss.y() - ms.y()
        else:
            return 0

    @checked
    def acrossDistance(self : Self) -> float:
        """
        Distance from static to mobile node across inline axis.
        """
        ss = self._static.scenePos()
        ms = self._mobile.scenePos()
        a = self._axis
        p = self._pol
        if a == Axis.H:
            return ms.x() - ss.x() if p == Polarity.POS else ss.x() - ms.x()
        elif a == Axis.V:
            return ms.y() - ss.y() if p == Polarity.POS else ss.y() - ms.y()
        else:
            return 0

    def sceneSpan(self : Self) -> QRectF:
        """The area that the jog takes up, in scene coordinates."""
        return self.mapToScene(self.boundingRect()).boundingRect()

    @checked
    def acrossCenter(self: Self) -> float:
        """Center of the across span (used for spatial ordering)."""
        ss = self._static.scenePos()
        ms = self._mobile.scenePos()
        if self._axis == Axis.H:
            return (ss.y() + ms.y()) / 2
        return (ss.x() + ms.x()) / 2

    @checked
    def isStraight(self: Self) -> bool:
        return self.acrossDistance() == 0

    @checked
    def prefLane(self: Self) -> float:
        """
        Midpoint lane the jog would like if unconstrained.
        """
        ss = self._static.scenePos()
        ms = self._mobile.scenePos()
        if self._axis == Axis.H:
            return (ss.x() + ms.x()) / 2
        return (ss.y() + ms.y()) / 2

    @checked
    def lane(self : Self) -> float | None:
        return self._lane

    @checked
    def setLane(self : Self, lane : float | None)  -> None:
        self._lane = lane
        self.updatePath()

    def updatePath(self : Self) -> None:
        static_spos = self._static.scenePos()
        sx = static_spos.x()
        sy = static_spos.y()
        mobile_spos = self._mobile.scenePos()
        dx = mobile_spos.x() - sx
        dy = mobile_spos.y() - sy
        path = QPainterPath()
        path.moveTo(0, 0)
        if self.isStraight() or self._lane is None:
            path.lineTo(dx, dy)
        elif self._axis == Axis.H:
            jog_x = self._lane - sx
            path.lineTo(jog_x, 0)
            path.lineTo(jog_x, dy)
            path.lineTo(dx, dy)
        elif self._axis == Axis.V:
            jog_y = self._lane - sy
            path.lineTo(0, jog_y)
            path.lineTo(dx, jog_y)
            path.lineTo(dx, dy)
        else:
            path.lineTo(dx, dy)
        self.setPath(path)


def _facing(node : NodeItem) -> tuple[Axis, Polarity] | None:
    """The way that a port or pin points, away from its body. None for a tap."""
    item = node.parentItem()
    if not isinstance(item, PortPinMixin) or not isinstance(item, QGraphicsItem):
        return None
    way = item.mapToScene(QPointF(-1, 0)) - item.mapToScene(QPointF(0, 0))
    if abs(way.x()) > abs(way.y()):
        return Axis.H, Polarity.POS if way.x() > 0 else Polarity.NEG
    return Axis.V, Polarity.POS if way.y() > 0 else Polarity.NEG


class RubberLinkItem(RubberJogItem):
    """
    For two pins that are on each other, one of which moves away. Draws a jog
    between them if they part the way that they point. Otherwise it is broken,
    and draws nothing: a wire would run back over the pins and their items.
    """

    # instance attributes
    _broken : bool = True
    _way    : tuple[Axis, Polarity] | None  # the way the static pin points

    @checked
    def __init__(self : Self, segment : SegmentItem, mobile : NodeItem) -> None:
        if (static := segment.otherNode(mobile)) is None:
            raise ValueError("static node is None")
        way = _facing(static)
        if way is None and (back := _facing(mobile)) is not None:
            way = back[0], _opposite(back[1])
        super().__init__(static, mobile, None if way is None else way[0])
        self._way = way
        if way is not None:
            self._pol = way[1]

    @override
    def sceneSpan(self : Self) -> QRectF:
        # what it would take up if it were not broken
        return QRectF(self._static.scenePos(), self._mobile.scenePos()).normalized()

    @checked
    def endsOn(self : Self, node : NodeItem) -> bool:
        return samePos(node, self._static) or samePos(node, self._mobile)

    def static(self : Self) -> NodeItem:
        return self._static

    def hasWay(self : Self) -> bool:
        """Whether there is any way that the pins could part, still joined."""
        return self._way is not None

    @checked
    def setBroken(self : Self, broken : bool) -> None:
        self._broken = broken
        self.updatePath()

    def fits(self : Self) -> bool:
        """Whether there is room for a jog between the pins."""
        if self._way is None or self.inlineDistance() <= 0:
            return False
        # a block pin may have moved round to another edge
        back = _facing(self._mobile)
        if back is not None and back != (self._way[0], _opposite(self._way[1])):
            return False
        offset = self._mobile.scenePos() - self._static.scenePos()
        across = offset.y() if self._way[0] == Axis.H else offset.x()
        return abs(across) < 1e-3 or self._lane is not None

    @override
    def updatePath(self : Self) -> None:
        if self._broken:
            self.setPath(QPainterPath())
        else:
            super().updatePath()


def _opposite(polarity : Polarity) -> Polarity:
    return Polarity.NEG if polarity == Polarity.POS else Polarity.POS


def _linesTouch(a : QLineF, b : QLineF) -> bool:
    """Whether two wires would connect: one ends on the other, or they
    overlap. A plain crossing does not connect."""
    def span(p : float, q : float) -> tuple[float, float]:
        return min(p, q), max(p, q)
    ax, ay = span(a.x1(), a.x2()), span(a.y1(), a.y2())
    bx, by = span(b.x1(), b.x2()), span(b.y1(), b.y2())
    if ax[1] < bx[0] or bx[1] < ax[0] or ay[1] < by[0] or by[1] < ay[0]:
        return False
    # they meet: is it a plain crossing of a horizontal and a vertical?
    a_through = bx[0] < ax[0] == ax[1] < bx[1] and ay[0] < by[0] == by[1] < ay[1]
    b_through = ax[0] < bx[0] == bx[1] < ax[1] and by[0] < ay[0] == ay[1] < by[1]
    return not (a_through or b_through)


@checked
def rubbersTouch(a : RubberItem, b : RubberItem) -> bool:
    """Whether two rubbers would join different nets where they are."""
    if any(samePos(p, q) for p in (a._static, a._mobile) for q in (b._static, b._mobile)):
        return False  # they share an end, so they are one net
    return any(_linesTouch(p, q) for p in a.geometry() for q in b.geometry())
