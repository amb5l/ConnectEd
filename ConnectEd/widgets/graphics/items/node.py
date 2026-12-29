from __future__ import annotations

from typing            import Self
from typing_extensions import override
from enum              import StrEnum

from PyQt6.QtCore    import QPointF, QXmlStreamWriter, QXmlStreamReader
from PyQt6.QtWidgets import QGraphicsPathItem, QGraphicsItem

from ....app             import logger

from ....core.check import checked
from ....core.utils import val2str

from ..scenes            import withScene

from .mixin              import ItemMixin

from .mixin.settings     import ItemSettingsMixin
from .mixin.presentation import ItemPresentationMixin
from .mixin.select       import ItemSelectMixin
from .mixin.change       import ItemChangeMixin
from .mixin.subscribe    import ItemSubscribeMixin

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..scenes.diagram import DiagramScene
    from .segment         import SegmentItem


SCENE_POS_CHANGE = "scenePos"


class NodeState(StrEnum):
    UNCONNECTED = "unconnected"
    CONNECTED   = "connected"
    JUNCTION    = "junction"
    NO_CONNECT  = "no_connect"


class NodeItem(
    ItemMixin,
    ItemSettingsMixin,
    ItemPresentationMixin,
    ItemSelectMixin,
    ItemChangeMixin,
    ItemSubscribeMixin,
    QGraphicsPathItem
):
    _JUNCTION_THRESHOLD : int

    # instance attributes
    _state : NodeState  # from the connections alone: see state()

    @checked
    def __init__(self : Self, parent : QGraphicsItem | None = None) -> None:
        super().__init__(parent)
        self._state = NodeState.UNCONNECTED
        self.initItem()
        self.onSettingsChanged()

    def onScenePositionChanged(self : Self, _pos : QPointF) -> None:
        """Notify all scene-position subscribers."""
        self.callSubscribers(SCENE_POS_CHANGE)

    @withScene
    def onConnectionChanged(self : Self, scene : DiagramScene | None = None) -> None:
        n = self.degree()
        self._state = \
            NodeState.JUNCTION    if n >= self._JUNCTION_THRESHOLD else \
            NodeState.CONNECTED   if n >= 1 else \
            NodeState.UNCONNECTED
        self.onSceneChanged()  # update pen, brush and graphics

    def state(self : Self) -> NodeState:
        """What to draw."""
        return self._state

    @withScene
    def refresh(self : Self, scene : DiagramScene) -> None:
        """Draw it again, as its state may have changed."""
        self.onSceneChanged(scene)

    def degree(self : Self) -> int:
        from ..scenes.diagram import DiagramScene
        scene = self.scene()
        if not isinstance(scene, DiagramScene):
            return 0
        if not scene.netlist.hasNode(self):
            return 0
        return scene.netlist.nodeDegree(self)

    def segments(self : Self) -> list[SegmentItem]:
        from ..scenes.diagram import DiagramScene
        scene = self.scene()
        if not isinstance(scene, DiagramScene):
            return []
        if not scene.netlist.hasNode(self):
            return []
        return scene.netlist.nodeSegments(self)

    @checked
    def toXml(
        self : Self,
        xw   : QXmlStreamWriter,
        id   : int | None = None
    ) -> None:
        xw.writeStartElement(self.settingsName())
        if id is not None:
            xw.writeAttribute("ID", str(id))
        xw.writeAttribute("X", val2str(self.scenePos().x()))
        xw.writeAttribute("Y", val2str(self.scenePos().y()))
        xw.writeEndElement()

    @classmethod
    @checked
    def fromXml(cls : type[Self], xr : QXmlStreamReader) -> tuple[int, QPointF]:
        id  = -1
        pos = QPointF()
        for xml_attr in xr.attributes():
            match xml_attr.name():
                case "ID":
                    id = int(xml_attr.value())
                case "X":
                    pos.setX(float(xml_attr.value()))
                case "Y":
                    pos.setY(float(xml_attr.value()))
                case _:
                    logger().warning(
                        f"Unexpected attribute: "
                        f"{xml_attr.name()}={xml_attr.value()}"
                    )
        return id, pos

    @override
    def _resourceKey(self : Self) -> tuple[NodeState, bool]:
        return (self.state(), self.isSelected())

    @override
    def _updateGraphics(self : Self, scene : DiagramScene) -> None:
        self.setPath(
            scene.resources.path(self.resourcesName(), self.state())
        )


class FreeNodeItem(NodeItem):
    _JUNCTION_THRESHOLD = 3

    @checked
    def __init__(
        self : Self,
        pos  : QPointF | None = None
    ) -> None:
        super().__init__()
        if pos is not None:
            self.setPos(pos)

    @override
    @classmethod
    @checked
    def fromXml(cls : type[Self], xr : QXmlStreamReader) -> tuple[int, Self]:  # pyright: ignore[reportIncompatibleMethodOverride]
        id  = -1
        pos = QPointF()
        for xml_attr in xr.attributes():
            match xml_attr.name():
                case "ID":
                    id = int(xml_attr.value())
                case "X":
                    pos.setX(float(xml_attr.value()))
                case "Y":
                    pos.setY(float(xml_attr.value()))
                case _:
                    logger().warning(
                        f"Unexpected attribute: "
                        f"{xml_attr.name()}={xml_attr.value()}"
                    )
        return id, cls(pos)


class FixedNodeItem(NodeItem):
    _JUNCTION_THRESHOLD = 2

    @override
    def state(self : Self) -> NodeState:
        """A pin marked no connect shows it even with a wire on it, so that the
        mistake can be seen."""
        from .port_pin import PortPinMixin
        parent = self.parentItem()
        if isinstance(parent, PortPinMixin) and parent.nc():
            return NodeState.NO_CONNECT
        return super().state()

    @override
    @checked
    def onSelectionChanged(self : Self, selected : bool) -> None:
        super().onSelectionChanged(selected)
        parent = self.parentItem()
        if parent is not None:
            parent.setSelected(selected)


@checked
def samePos(node1 : NodeItem, node2 : NodeItem) -> bool:
    """Whether two nodes are on each other. Turning an item can leave its
    nodes a rounding error away from the grid."""
    return (node1.scenePos() - node2.scenePos()).manhattanLength() < 1e-3


@checked
def fixedNodes(item : QGraphicsItem) -> list[FixedNodeItem]:
    """The item's connection nodes: itself, or any of its descendants."""
    nodes : list[FixedNodeItem] = [item] if isinstance(item, FixedNodeItem) else []
    for child in item.childItems():
        nodes.extend(fixedNodes(child))
    return nodes


@checked
def notifyRenamed(item : QGraphicsItem) -> None:
    """Tell the netlist that a name which the item gives its nets changed."""
    from ..scenes.diagram import DiagramScene
    if isinstance(scene := item.scene(), DiagramScene):
        scene.netlist.onNodesRenamed(fixedNodes(item))


class TapMajorNodeItem(FixedNodeItem):
    @override
    @classmethod
    def resourcesName(cls : type[Self]) -> str:
        return "FixedNode"


class TapMinorNodeItem(FixedNodeItem):
    @override
    @classmethod
    def resourcesName(cls : type[Self]) -> str:
        return "FixedNode"


# Pin/tap attachment nodes used by diagram connectivity APIs (not free vertices).
PinNodeItem = FixedNodeItem
TapNodeItem = TapMajorNodeItem | TapMinorNodeItem
AttachedNodeItem = FixedNodeItem | TapMajorNodeItem | TapMinorNodeItem
