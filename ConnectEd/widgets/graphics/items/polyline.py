from __future__ import annotations

from typing            import Self
from typing_extensions import override
from dataclasses       import dataclass

from PyQt6.QtCore    import QPointF, QRectF, \
                            QXmlStreamWriter, QXmlStreamReader
from PyQt6.QtWidgets import QGraphicsPathItem, QMenu, QGraphicsItem
from PyQt6.QtGui     import QAction

from ....app          import logger

from ....core.check import checked
from ....core.types import DataKind, RectHandleId
from ....core.utils import val2str

from ...dialogs.arc   import ArcDialog

from ..properties   import PropertySpec
from ..xml          import fromXmlProperties
from ..painter_path import PainterPath

from .grip import GripShape, GripShapeMixin, GripItem, ResizeGripItem
from .role import DecorativeItem

from .mixin.transform import ItemTransformMixin, offsetFromScene
from .mixin.handle    import ItemRectHandlesMixin, resizedRect
from .mixin.xml       import ItemXmlMixin
from .mixin.clone     import ItemCloneMixin
from .mixin.primary   import PrimaryItemMixin

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..scenes.diagram import DiagramScene
    from ..views.diagram  import DiagramView


class PolyVtxItem(GripShapeMixin, GripItem):
    # class attributes
    _SHAPE = GripShape.DIAMOND

    # instance attributes
    _index : int  # index of vertex

    @checked
    def __init__(
        self   : Self,
        parent : PolylineItem,
        index  : int,
        pos    : QPointF | None = None
    ) -> None:
        self._index = index
        super().__init__(parent, pos)

    @checked
    def index(self : Self) -> int:
        return self._index

    @checked
    def moveBy(
        self : Self,
        dx   : float | QPointF,
        dy   : float | None = None
    ) -> None:
        """Move the vertex by a scene offset."""
        delta = dx if isinstance(dx, QPointF) \
            else QPointF(dx, dy if dy is not None else 0.0)
        if not isinstance(parent := self.parentItem(), PolylineItem):
            raise TypeError("Bad parent")
        if self.index() == 0 and parent.selectMode() == 0:
            parent.moveBy(delta.x(), delta.y())
        else:
            self.setPos(self.pos() + offsetFromScene(parent, delta))
            parent.updatePath()

    @checked
    def ctxMenuItems(
        self : Self,
        view : DiagramView,
        spos : QPointF
    ) -> list[QAction | QMenu]:
        items = []
        return items

    @checked
    def toXml(self : Self, xw : QXmlStreamWriter) -> None:
        xw.writeStartElement(self.__class__.__name__.removesuffix("Item"))
        xw.writeAttribute("X", val2str(self.pos().x()))
        xw.writeAttribute("Y", val2str(self.pos().y()))
        xw.writeEndElement()


class PolySegItem(GripShapeMixin, GripItem):
    # class attributes
    _SHAPE = GripShape.ARROW

    # instance attributes
    _v1    : PolyVtxItem   # start vertex
    _v2    : PolyVtxItem   # end vertex
    _sweep : float | None  # arc sweep angle (-180..180), +ve = CCW/RHS, None for line

    @checked
    def __init__(
        self   : Self,
        parent : PolylineItem,
        v1     : PolyVtxItem,
        v2     : PolyVtxItem,
        sweep  : float | None = None
    ) -> None:
        super().__init__(parent, QPointF(0, 0))
        self._v1 = v1
        self._v2 = v2
        self._sweep = sweep

    @checked
    def v1(self : Self) -> PolyVtxItem:
        return self._v1

    @checked
    def v2(self : Self) -> PolyVtxItem:
        return self._v2

    @checked
    def sweep(self : Self) -> float | None:
        return self._sweep

    @checked
    def setSweep(self : Self, angle : float | None) -> None:
        self._sweep = angle

    @checked
    def ctxMenuItems(
        self : Self,
        view : DiagramView,
        spos : QPointF
    ) -> list[QAction | QMenu]:
        items = []
        a = self.sweep()
        items.append(view.action("Line", self._toLine, a is None))
        a_text = f" ({a}°)" if a is not None else ""
        items.append(view.action(
            f"Arc{a_text}...", lambda: self._toArc(view), a is not None
        ))
        return items

    @checked
    def _toLine(self : Self) -> None:
        if self.sweep() is None:
            return
        if (scene := self.scene()) is None:
            raise TypeError("No scene")
        scene.editPolySeg(self, None, undoable=True)

    @checked
    def _toArc(self : Self, view : DiagramView) -> None:
        if (sweep := self.sweep()) is None:
            sweep = 0.0
        dialog = ArcDialog(sweep, view)
        if dialog.exec():
            if (scene := self.scene()) is None:
                raise TypeError("No scene")
            scene.editPolySeg(self, dialog.getAngle(), undoable=True)


@dataclass
class PolylineMoveState:
    pos      : QPointF
    vertices : list[QPointF]


class PolylineResizeGripItem(ResizeGripItem):
    """Grip for resizing polyline items."""

    @override
    @checked
    def moveSave(self : Self) -> tuple[QPointF, list[QPointF]]:  # pyright: ignore[reportIncompatibleMethodOverride]
        """The item's position and its vertices.

        Moving the grip back does not undo a resize: a drag past the opposite
        side cannot be scaled back, and scaling there and back need not land
        the vertices exactly where they were.
        """
        if not isinstance(item := self.item(), PolylineItem):
            raise TypeError("Bad item")
        return item.pos(), [v.pos() for v in item.vertices()]

    @override
    @checked
    def moveRestore(self : Self, state : tuple[QPointF, list[QPointF]]) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        if not isinstance(item := self.item(), PolylineItem):
            raise TypeError("Bad item")
        pos, vertices = state
        item.setPos(pos)
        for i, v in enumerate(item.vertices()):
            v.setPos(vertices[i])
        item.updatePath()


class PolylineItem(
    DecorativeItem,
    ItemTransformMixin,
    ItemRectHandlesMixin,
    PrimaryItemMixin,
    QGraphicsPathItem
):
    # class attributes
    _SELECT_MODES    = 2
    _RESIZE_GRIP_CLS = PolylineResizeGripItem

    _PROPERTIES_CLOSED = {
        "Closed" : PropertySpec["PolylineItem"](
            kind   = DataKind.BOOL,
            getter = lambda self: self.closed(),
            setter = lambda self, value: self.setClosed(value)
        )
    }
    _PROPERTIES = \
        _PROPERTIES_CLOSED                       | \
        ItemTransformMixin._PROPERTIES_NO_ORIGIN | \
        PrimaryItemMixin._PROPERTIES_LINE

    # instance attributes
    _vertices : list[PolyVtxItem]  # list of vertex grips
    _segments : list[PolySegItem]  # list of segment grips
    _closed   : bool               # whether the polyline is closed (a polygon)

    _line_color = None # enable per-item appearance control
    _line_width = None # enable per-item appearance control
    _line_style = None # enable per-item appearance control
    _fill_color = None # enable per-item appearance control
    _fill_style = None # enable per-item appearance control

    @checked
    def __init__(
        self     : Self,
        pos      : QPointF       | None = None,
        vertices : list[QPointF] | None = None,
        closed   : bool = False,
        parent   : QGraphicsItem | None = None,
        fresh    : bool = True
    ) -> None:
        super().__init__(parent)
        self.initItem(fresh)
        self.setPos(pos or QPointF())
        # initialize vertices and segments
        self._vertices = []
        self._segments = []
        self._closed = closed
        self.addVertex(self.pos())  # origin vertex (always at local (0,0))
        for vertex in vertices or []:
            self.addVertex(vertex)
        self._buildSegments()
        # build path
        self.updatePath()
        self._select_mode = 1 if fresh else 0

    @override
    @checked
    def onSceneChanged(self : Self, scene : DiagramScene | None) -> None:
        """Initialize vertices, segments, and APs on scene change."""
        super().onSceneChanged(scene)
        for vtx in self._vertices:
            vtx.onSceneChanged(scene)
        for seg in self._segments:
            seg.onSceneChanged(scene)
        if hasattr(self, '_handles'):
            for h in self._handles.values():
                h._grip.onSceneChanged(scene)

    @override
    def onSelectionModeChanged(self : Self) -> None:
        scene : DiagramScene | None = self.scene()
        if scene is not None:
            scene.updateGrips()

    @checked
    def vertices(self : Self) -> list[PolyVtxItem]:
        return self._vertices

    @checked
    def vertexCount(self : Self) -> int:
        return len(self._vertices)

    @checked
    def vertex(self : Self, index : int) -> PolyVtxItem:
        return self._vertices[index]

    @checked
    def addVertex(
        self  : Self,
        pos   : QPointF,
        sweep : float | None = None
    ) -> PolyVtxItem:
        """Add a new vertex."""
        vtx = PolyVtxItem(self, len(self._vertices), pos - self.pos())
        self._vertices.append(vtx)
        if self.vertexCount() > 1:
            self._segments.append(PolySegItem(self, self._vertices[-2], vtx, sweep))
        self.updatePath()
        # ensure grip visibility during interaction
        self.setGripsVisible(self.isSelected() and self.selectMode() == 1)
        return vtx

    @checked
    def delLastVertex(self : Self) -> None:
        """Delete the last vertex."""
        seg = self._segments.pop()
        seg.setParentItem(None)
        vtx = self._vertices.pop()
        vtx.setParentItem(None)
        self.updatePath()
        # ensure grip visibility during interaction
        self.setGripsVisible(self.isSelected() and self.selectMode() == 1)

    @checked
    def setLastVertexPos(self : Self, pos : QPointF) -> None:
        """Set position of last vertex."""
        self._vertices[-1].setPos(pos - self.pos())
        self.updatePath()

    @checked
    def segment(self : Self, index : int) -> PolySegItem:
        return self._segments[index]

    @checked
    def lastSegment(self : Self) -> PolySegItem:
        return self._segments[-1]

    @checked
    def closed(self : Self) -> bool:
        return self._closed

    @checked
    def setClosed(self : Self, closed : bool) -> None:
        self._closed = closed
        self.updatePath()
        self.properties["Closed"].notify()

    @checked
    def close(self : Self, sweep : float | None = None) -> None:
        self._segments.append(PolySegItem(
            self, self._vertices[-1], self._vertices[0], sweep
        ))
        self.setClosed(True)

    @checked
    def open(self : Self) -> None:
        seg = self._segments.pop()
        seg.setParentItem(None)
        self.setClosed(False)

    @checked
    def handleRect(self : Self) -> QRectF:
        return self.rect()

    @checked
    def rect(self : Self) -> QRectF:
        return self.path().controlPointRect()

    @override
    @checked
    def resizeHandleBy(self : Self, id : RectHandleId, d : QPointF) -> None:
        """Scale the vertices. The rectangle need not start at the item's
        origin, which is the first vertex."""
        old = self.rect()
        new = resizedRect(old, id, d)
        # a polyline with no width or height has none to scale
        scale_x = new.width()  / old.width()  if old.width()  else 1.0
        scale_y = new.height() / old.height() if old.height() else 1.0
        # the side that stays: where it is, and which side it is afterwards
        fixed   = QPointF(
            old.right()  if "Left" in id.value else old.left(),
            old.bottom() if "Top"  in id.value else old.top()
        )
        at_right  = fixed.x() > new.center().x()
        at_bottom = fixed.y() > new.center().y()
        place     = self.mapToParent(fixed)
        origin    = self._vertices[0].pos()
        for vertex in self._vertices:
            offset = vertex.pos() - origin
            vertex.setPos(QPointF(offset.x() * scale_x, offset.y() * scale_y))
        self.updatePath()
        # The path's own rectangle, as arcs do not scale with the vertices
        rect  = self.rect()
        fixed = QPointF(
            rect.right()  if at_right  else rect.left(),
            rect.bottom() if at_bottom else rect.top()
        )
        self.setPos(self.pos() + place - self.mapToParent(fixed))

    @override
    def setGripsVisible(self : Self, visible : bool) -> None:
        super().setGripsVisible(visible)
        show_vtx = visible and self.selectMode() == 1
        for i, vertex in enumerate(self._vertices):
            vertex.setVisible((visible and i == 0) or show_vtx)
        for segment in self._segments:
            segment.setVisible(show_vtx)

    @checked
    def ctxMenuItems(
        self : Self,
        view : DiagramView,
        spos : QPointF
    ) -> list[QAction | QMenu]:
        items = []
        return items

    @checked
    def updatePath(self : Self) -> None:
        """Rebuild path from vertices."""
        # adjust number of segments as required
        if len(self._segments) == len(self._vertices) - 1:
            if self._closed:
                # Add closing segment from last vertex to first vertex
                self._segments.append(PolySegItem(
                    self, self._vertices[-1], self._vertices[0], None
                ))
        elif len(self._segments) == len(self._vertices):
            if not self._closed:
                self._segments.pop()
        else:
            logger().warning(
                f"Invalid number of segments vs vertices: "
                f"{len(self._segments)} vs {len(self._vertices)}"
            )
            self._buildSegments()
        # build path
        path = PainterPath()
        for i, v in enumerate(self._vertices):
            if i == 0:
                v_prev = v.pos()
                path.moveTo(v_prev)
            else:
                sweep = self._segments[i-1].sweep()
                if sweep is None:
                    path.lineTo(v.pos())
                else:
                    path.arcSpanTo(v.pos(), sweep)
                mid_pos = path.currentMidPos()
                if mid_pos is None:
                    raise TypeError("No mid pos")
                angle = path.currentAngle()
                if angle is None:
                    raise TypeError("No angle")
                self._segments[i-1].setPos(mid_pos)
                self._segments[i-1].setRotation(angle)
                v_prev = v.pos()
        # handle closed case
        if self._closed:
            if (sweep := self._segments[-1].sweep()) is None:
                path.lineTo(self._vertices[0].pos())
            else:
                path.arcSpanTo(self._vertices[0].pos(), sweep)
            self._segments[-1].setPos(path.currentMidPos())
            self._segments[-1].setRotation(path.currentAngle())
            path.closeSubpath()
        # update path
        self.setPath(path)
        # update handles
        if hasattr(self, '_handles'):
            self.updateHandlePositions()

    @override
    @checked
    def toXml(self : Self, xw : QXmlStreamWriter) -> None:
        self.toXmlBegin(xw)
        # serialise segments
        for vtx, seg in zip(self._vertices[1:], self._segments, strict=False):
            xw.writeStartElement("Segment")
            xw.writeAttribute("X", val2str(vtx.pos().x()))
            xw.writeAttribute("Y", val2str(vtx.pos().y()))
            sweep = seg.sweep()
            if sweep is not None and sweep != 0:
                xw.writeAttribute("Sweep", val2str(sweep))
            xw.writeEndElement()
        # the closing segment has no vertex of its own; written only if an arc
        if self._closed and (sweep := self._segments[-1].sweep()):
            xw.writeStartElement("ClosingSegment")
            xw.writeAttribute("Sweep", val2str(sweep))
            xw.writeEndElement()
        self.toXmlChildren(xw)
        self.toXmlEnd(xw)

    @override
    @checked
    @classmethod
    def fromXml(
        cls    : type[Self],
        xr     : QXmlStreamReader,
        parent : QGraphicsItem | None = None
    ) -> Self:
        xml_item_name = cls.__name__.removesuffix("Item")
        instance : PolylineItem = cls(fresh=False)
        fromXmlProperties(instance, xr)
        # Closed is read before there are any vertices to close: open the
        # polyline while they are added, and close it afterwards
        if closed := instance.closed():
            instance.open()
        closing_sweep : float | None = None
        # deserialise segments
        while not (xr.isEndElement() and xr.name() == xml_item_name):
            if xr.isStartElement():
                item_name = xr.name()
                if item_name == "Segment":
                    xml_attrs = xr.attributes()
                    x = None
                    y = None
                    sweep = None
                    for xml_attr in xml_attrs:
                        match xml_attr.name():
                            case "X":
                                x = float(xml_attr.value())
                            case "Y":
                                y = float(xml_attr.value())
                            case "Sweep":
                                sweep = float(xml_attr.value())
                            case _:
                                logger().warning(
                                    f"Unexpected attribute: {xml_attr.name()}"
                                )
                    if x is not None and y is not None:
                        # XML stores local coords (relative to polyline origin);
                        # addVertex expects parent coords.
                        instance.addVertex(QPointF(x, y) + instance.pos(), sweep)
                elif item_name == "ClosingSegment":
                    closing_sweep = float(xr.attributes().value("Sweep"))
                elif not instance.fromXmlChild(xr):
                    logger().warning(f"Unexpected element: {item_name}")
            xr.readNext()
        if closed:
            instance.close(closing_sweep)
        ItemXmlMixin.fromXmlRefresh(instance)
        instance.properties["Closed"].notify()
        return instance

    @checked
    def _buildSegments(self : Self) -> None:
        """Build segments from vertices. Default to lines not arcs."""
        self._segments = []
        n = len(self._vertices)
        if n < 2:  # degenerate case
            return
        for i in range(n - 1):
            v1 = self._vertices[i]
            v2 = self._vertices[i+1]
            self._segments.append(PolySegItem(self, v1, v2))
            if i == n - 1 and self._closed:
                self._segments.append(PolySegItem(self, v2, self._vertices[0]))

    @override
    @checked
    def _cloneAfter(self : Self, clone : ItemCloneMixin) -> None:
        """Copy vertex graph and segment sweeps after ItemCloneMixin clone."""
        if not isinstance(clone, PolylineItem):
            raise TypeError("Bad clone")
        # the Closed property was copied before there were vertices to close
        if clone.closed():
            clone.open()
        for i in range(1, self.vertexCount()):
            clone.addVertex(
                self.vertex(i).pos() + clone.pos(),
                self.segment(i - 1).sweep(),
            )
        if self.closed():
            clone.close(self.segment(self.vertexCount() - 1).sweep())
