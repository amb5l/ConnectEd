from __future__ import annotations

import networkx

from typing      import Self, cast
from dataclasses import dataclass, field
from enum        import IntEnum

from PyQt6.QtCore import QPointF, QLineF, QTimer

from .....app            import logger

from .....core.defs  import PITCH
from .....core.types import Direction, NetKind
from .....core.expr  import evaluate
from .....core.check import checked

from ...items.node       import NodeItem, FreeNodeItem, FixedNodeItem, \
                                TapMajorNodeItem, TapMinorNodeItem
from ...items.net_label  import NetLabelItem
from ...items.tap        import TapItem
from ...items.port       import PortItem
from ...items.gate_pin   import GatePinItem
from ...items.block_pin  import BlockPinItem
from ...items.symbol_pin import SymbolPinItem
from ...items.gate       import GateItem
from ...items.block      import BlockItem
from ...items.symbol     import SymbolInstanceItem
from ...items.segment    import SegmentItem

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from . import DiagramScene


PinParent = GateItem | BlockItem | SymbolInstanceItem


class NameRank(IntEnum):
    """What a net name comes from. The lowest rank wins (doc/NET_NAMES.md)."""
    LABEL  = 0
    TAP    = 1
    INPUT  = 2
    BIDIR  = 3
    OUTPUT = 4
    PIN    = 5


_RANK_TEXT = {
    NameRank.LABEL  : "net label",
    NameRank.TAP    : "bus tap",
    NameRank.INPUT  : "input port",
    NameRank.BIDIR  : "bidirectional port",
    NameRank.OUTPUT : "output port",
}

_PORT_RANK = {
    Direction.IN  : NameRank.INPUT,
    Direction.BI  : NameRank.BIDIR,
    Direction.OUT : NameRank.OUTPUT,
}


@dataclass(slots=True, frozen=True)
class NetName:
    """A name that something on a subnet gives it."""
    rank   : NameRank
    base   : str              # blank if it gives a bus range but no name
    suffix : str | None       # None if it does not say which part of a bus
    order  : tuple[str, str]  # settles ties within a rank

    def sortKey(self : Self) -> tuple[int, bool, tuple[str, str]]:
        return self.rank, self.base == "", self.order


# The names of a net in conflict, and what each comes from. The one used is first.
Conflict = tuple[tuple[str, NameRank], ...]


@dataclass(slots=True, eq=False)
class Subnet:
    """Corresponds to a connected component of the graph."""
    id     : int | None    = None  # None = uninitialised
    name   : str | None    = None  # None = unresolved
    suffix : str | None    = None  # None = unresolved
    nodes  : set[NodeItem] = field(default_factory=set)
    names  : list[NetName] = field(default_factory=list)  # the winner first
    net    : Net | None    = None  # back-reference to parent net


@dataclass(slots=True)
class Net:
    """
    Either a single unresolved (unnamed) subnet,
    or one or more subnets with the same name.
    """
    name    : str | None = None  # base name (e.g. "data"); None when unresolved
    suffix  : str | None = None  # aggregate suffix across subnets
    subnets : set[int]   = field(default_factory=set)  # subnet IDs


class Netlist:
    # _nets keying:
    #   - resolved net  -> str key (the base name, e.g. _nets["data"])
    #   - unresolved    -> int key (the sole subnet's id, e.g. _nets[42])

    _scene       : DiagramScene
    _graph       : networkx.Graph
    _subnets     : dict[int, Subnet]
    _node2subnet : dict[NodeItem, int]
    _subnet_id   : int
    _nets        : dict[str | int, Net]
    _subnet2net  : dict[int, str | int]
    _labels      : dict[NetLabelItem, None]  # those in the scene, oldest first
    _moved       : set[SegmentItem]          # see onSegmentMoved
    _reported    : set[Conflict]  # name conflicts already logged
    _report      : QTimer

    @checked
    def __init__(self : Self, scene : DiagramScene) -> None:
        self._scene       = scene
        self._graph       = networkx.Graph()
        self._subnets     = {}
        self._node2subnet = {}
        self._subnet_id   = 0
        self._nets        = {}
        self._subnet2net  = {}
        self._labels      = {}
        self._moved       = set()
        self._reported    = set()
        # Names pass through states nobody sees while a file loads or a command
        # runs, so conflicts are reported when control returns to the event loop.
        self._report = QTimer(scene)
        self._report.setSingleShot(True)
        self._report.setInterval(0)
        self._report.timeout.connect(self.reportConflicts)

    # -- node methods ------------------------------------------------------

    @checked
    def nodes(self : Self) -> list[NodeItem]:
        return list(self._graph.nodes())

    @checked
    def hasNode(self : Self, node : NodeItem) -> bool:
        return node in self._graph

    @checked
    def nodeDegree(self : Self, node : NodeItem) -> int:
        """Number of segments connected to the node."""
        from networkx.classes.reportviews import DegreeView
        return cast(DegreeView, self._graph.degree)[node]

    @checked
    def nodeSegments(self : Self, node : NodeItem) -> list[SegmentItem]:
        """Edges connected to the node."""
        iterator = self._graph.edges(node, data=True)
        return [data["segment"] for _, _, data in iterator]

    @checked
    def nodeSubnet(self : Self, node : NodeItem) -> Subnet | None:
        subnet_id = self._node2subnet.get(node, None)
        return None if subnet_id is None else self._subnets[subnet_id]

    @checked
    def nodeNameSuffixType(self : Self, node : NodeItem) -> tuple[str, str, str]:
        full_name = None
        if isinstance(node, FreeNodeItem):
            for label in self.labelsTouchingSubnet({node}):
                if label.name() == "Name":
                    full_name = label.value()
                    break
        elif isinstance(node, FixedNodeItem):
            node_parent = node.parentItem()
            if isinstance(node_parent, PortItem):
                full_name = node_parent.name()
            elif isinstance(node_parent, GatePinItem | BlockPinItem | SymbolPinItem):
                pin_parent = node_parent.parentItem()
                if not isinstance(pin_parent, PinParent):
                    logger().error("Bad pin parent")
                    return "", "", "?"
                label = pin_parent.reference()
                pin_name = node_parent.name()
                full_name = f"{label}_{pin_name}" if label else pin_name
        if full_name is None:
            return "", "", "?"
        base_name, suffix = _netNameAndSuffix(full_name)
        return base_name, suffix, "?"

    @checked
    def removeNodes(self : Self, nodes : NodeItem | list[NodeItem]) -> None:
        if isinstance(nodes, NodeItem):
            nodes = [nodes]
        affected_subnets : set[Subnet] = set()
        for node in nodes:
            if node not in self._graph:
                continue
            self._graph.remove_node(node)
            if (subnet := self.nodeSubnet(node)) is not None:
                self._node2subnet.pop(node, None)
                subnet.nodes.discard(node)
                if not subnet.nodes:
                    self._removeSubnet(subnet)
                else:
                    affected_subnets.add(subnet)
        self._resolveSubnets(affected_subnets)

    # -- segment methods ---------------------------------------------------

    @checked
    def segments(self : Self) -> list[SegmentItem]:
        return [data["segment"] for _, _, data in self._graph.edges(data=True)]

    @checked
    def hasSegment(self : Self, node1 : NodeItem, node2 : NodeItem) -> bool:
        return self._graph.has_edge(node1, node2)

    @checked
    def segmentNetKind(self : Self, seg : SegmentItem) -> NetKind:
        if (node := seg.node1() or seg.node2()) is None:
            return NetKind.UNRESOLVED
        if (subnet := self.nodeSubnet(node)) is None:
            return NetKind.UNRESOLVED
        net = subnet.net
        if net is not None and net.suffix is not None:
            return _netKindFromSuffix(net.suffix)
        if subnet.suffix is not None:
            return _netKindFromSuffix(subnet.suffix)
        return NetKind.UNRESOLVED

    @checked
    def addSegment(self : Self, seg : SegmentItem) -> None:
        node1 = seg.node1()
        node2 = seg.node2()
        assert node1 is not None and node2 is not None
        for node in (node1, node2):
            if node not in self._graph:
                self._graph.add_node(node)
        self._graph.add_edge(node1, node2, segment=seg)
        subnet1 = self.nodeSubnet(node1)
        subnet2 = self.nodeSubnet(node2)
        if subnet1 is None and subnet2 is None:
            self._resolveSubnet(self._newSubnet({node1, node2}))
        elif subnet1 is None and subnet2 is not None:
            self._addNodesToSubnet(subnet2, node1)
            self._resolveSubnet(subnet2)
        elif subnet2 is None and subnet1 is not None:
            self._addNodesToSubnet(subnet1, node2)
            self._resolveSubnet(subnet1)
        elif subnet1 is subnet2:
            pass
        elif subnet1 is not None and subnet2 is not None:
            subnet1.nodes |= subnet2.nodes
            for node in subnet2.nodes:
                if subnet1.id is None:
                    raise ValueError("Subnet ID is None")
                self._node2subnet[node] = subnet1.id
            self._detachSubnetFromNet(subnet2)
            if subnet2.id is None:
                raise ValueError("Subnet ID is None")
            self._subnets.pop(subnet2.id, None)
            self._resolveSubnet(subnet1)
        if (subnet := self.nodeSubnet(node1)) is not None:
            self._refreshSegments([subnet])

    @checked
    def removeSegment(self : Self, node1 : NodeItem, node2 : NodeItem) -> None:
        if not self._graph.has_edge(node1, node2):
            return
        self._graph.remove_edge(node1, node2)
        subnet1 = self.nodeSubnet(node1)
        subnet2 : Subnet | None = None
        if subnet1 is not None \
        and not networkx.has_path(self._graph, node1, node2):
            nodes1 = networkx.node_connected_component(self._graph, node1)
            nodes2 = networkx.node_connected_component(self._graph, node2)
            if len(nodes1) < len(nodes2):
                nodes1, nodes2 = nodes2, nodes1
            evicted = subnet1.nodes - nodes1
            subnet1.nodes = nodes1
            for node in evicted:
                if self._node2subnet.get(node) == subnet1.id:
                    self._node2subnet.pop(node, None)
            subnet2 = self._newSubnet(nodes2)
            self._dropIsolated(node1)
            self._dropIsolated(node2)
            if subnet1.id in self._subnets:
                self._resolveSubnet(subnet1)
            if subnet2.id in self._subnets:
                self._resolveSubnet(subnet2)
            refresh : list[Subnet] = [
                subnet for subnet in (subnet1, subnet2)
                if subnet is not None and subnet.id in self._subnets
            ]
            if refresh:
                self._refreshSegments(refresh)
        elif subnet1 is not None:
            # Still one subnet, but the removed segment may have carried the
            # only net label naming it, so resolve the name again.
            self._resolveSubnet(subnet1)
            self._refreshSegments([subnet1])
            self._dropIsolated(node1)
            self._dropIsolated(node2)
        else:
            self._dropIsolated(node1)
            self._dropIsolated(node2)

    @checked
    def replaceSegmentNode(
        self     : Self,
        segment  : SegmentItem,
        node_old : NodeItem,
        node_new : NodeItem
    ) -> None:
        if (node_other := segment.otherNode(node_old)) is None:
            return
        self.removeSegment(node_old, node_other)
        segment.changeNode(node_old, node_new)
        self.addSegment(segment)

    @checked
    def _dropIsolated(self : Self, node : NodeItem) -> None:
        """Remove a degree-0 node from the graph and subnet layer."""
        if node in self._graph and self.nodeDegree(node) != 0:
            return
        if node not in self._graph and self.nodeSubnet(node) is None \
        and not self._subnetsContainingNode(node):
            return
        affected_subnets : set[Subnet] = set()
        if (subnet := self.nodeSubnet(node)) is not None:
            self._node2subnet.pop(node, None)
            subnet.nodes.discard(node)
            if not subnet.nodes:
                self._removeSubnet(subnet)
            else:
                affected_subnets.add(subnet)
        for subnet_id in self._subnetsContainingNode(node):
            if subnet_id not in self._subnets:
                continue
            subnet = self._subnets[subnet_id]
            subnet.nodes.discard(node)
            if not subnet.nodes:
                self._removeSubnet(subnet)
            else:
                affected_subnets.add(subnet)
        if node in self._graph:
            self._graph.remove_node(node)
        if affected_subnets:
            self._resolveSubnets(affected_subnets)

    # -- subnet methods ----------------------------------------------------

    @checked
    def subnets(self : Self) -> dict[int, Subnet]:
        return self._subnets

    # -- net methods -------------------------------------------------------

    @checked
    def nets(self : Self) -> dict[str | int, Net]:
        return self._nets

    @checked
    def addNetLabel(self : Self, label : NetLabelItem) -> None:
        """Called by a label when it joins the scene."""
        self._labels[label] = None

    @checked
    def removeNetLabel(self : Self, label : NetLabelItem) -> None:
        """Called by a label when it leaves the scene."""
        self._labels.pop(label, None)

    @checked
    def netLabels(self : Self) -> list[NetLabelItem]:
        """The net labels in the scene, the oldest first."""
        return list(self._labels)

    @checked
    def labelsTouchingSegment(
        self : Self,
        seg  : SegmentItem,
    ) -> list[NetLabelItem]:
        line = seg.sceneLine()
        return [
            label for label in self._labels
            if label.name() == "Name"
            and _lineTouches(line, label.originScenePos())
        ]

    @checked
    def labelTouchesSegment(
        self  : Self,
        label : NetLabelItem,
        seg   : SegmentItem,
    ) -> bool:
        return label.name() == "Name" \
            and _lineTouches(seg.sceneLine(), label.originScenePos())

    @checked
    def labelsTouchingSubnet(
        self  : Self,
        nodes : set[NodeItem],
    ) -> list[NetLabelItem]:
        labels   : list[NetLabelItem] = []
        seen     : set[NetLabelItem]  = set()
        seen_seg : set[SegmentItem] = set()
        for node in nodes:
            for seg in self.nodeSegments(node):
                if seg in seen_seg:
                    continue
                seen_seg.add(seg)
                for label in self.labelsTouchingSegment(seg):
                    if label in seen:
                        continue
                    seen.add(label)
                    labels.append(label)
        return labels

    @checked
    def subnetsForLabel(
        self  : Self,
        label : NetLabelItem,
    ) -> set[Subnet]:
        origin  = label.originScenePos()
        subnets : set[Subnet] = set()
        for seg in self.segments():
            if not _lineTouches(seg.sceneLine(), origin):
                continue
            for endpoint in (seg.node1(), seg.node2()):
                if endpoint is None:
                    continue
                subnet = self.nodeSubnet(endpoint)
                if subnet is not None:
                    subnets.add(subnet)
        return subnets

    @checked
    def onNetLabelChanged(self : Self, label : NetLabelItem) -> None:
        current = self.subnetsForLabel(label)
        current_ids = {subnet.id for subnet in current}
        affected = list(current)
        # A label dragged off a segment no longer touches that subnet, so
        # the subnet must be resolved again and drop this label's name, even if
        # that is not the name in use: it may be in conflict with it.
        if label.name() == "Name" and label.value():
            base, suffix = _netNameAndSuffix(label.value())
            for subnet in self._subnets.values():
                if subnet.id not in current_ids and any(
                    (name.rank, name.base, name.suffix)
                    == (NameRank.LABEL, base, suffix)
                    for name in subnet.names
                ):
                    affected.append(subnet)
        if affected:
            self._resolveSubnets(affected)
            self._scene.netlistChanged.emit()

    @checked
    def onSegmentMoved(self : Self, seg : SegmentItem) -> None:
        """Note that a wire has changed shape, so that net labels may have
        come onto it or left it. Its net is named again by nameMovedSegments,
        when the edit is complete: the items in it move one at a time, and a
        wire passes over labels that it does not end up on."""
        node1, node2 = seg.node1(), seg.node2()
        if node1 is not None and node2 is not None \
        and self.hasSegment(node1, node2):
            self._moved.add(seg)

    def nameMovedSegments(self : Self) -> None:
        """Name again the nets of wires that have changed shape."""
        if not self._moved:
            return
        nodes = [seg.node1() for seg in self._moved]
        self._moved.clear()
        affected = {
            subnet for node in nodes
            if node is not None and (subnet := self.nodeSubnet(node)) is not None
        }
        before = {subnet: (subnet.name, subnet.suffix) for subnet in affected}
        self._resolveSubnets(affected)
        if any(before[s] != (s.name, s.suffix) for s in affected):
            # see onNodesRenamed
            self._refreshSegments(list(self._subnets.values()))

    @checked
    def onNodesRenamed(self : Self, nodes : list[FixedNodeItem]) -> None:
        """Name nets again after a change to a port's name or direction, a
        pin's name, or the reference of the part that the pins belong to."""
        affected = {
            subnet for node in nodes
            if (subnet := self.nodeSubnet(node)) is not None
        }
        if not affected:
            return
        self._resolveSubnets(affected)
        # Whether a wire is drawn as a bus depends on its whole net, so other
        # subnets that shared the old name, or share the new one, may change.
        self._refreshSegments(list(self._subnets.values()))
        self._scene.netlistChanged.emit()

    @checked
    def conflicts(self : Self) -> list[Conflict]:
        """The nets that labels, taps and ports give more than one name."""
        found : list[Conflict] = []
        for subnet in self._subnets.values():
            ranks : dict[str, NameRank] = {}
            for name in subnet.names:
                if name.base and name.rank != NameRank.PIN:
                    ranks.setdefault(name.base, name.rank)
            conflict = tuple(ranks.items())
            if len(conflict) > 1 and conflict not in found:
                found.append(conflict)
        return found

    def reportConflicts(self : Self) -> None:
        """Log each name conflict once, until it is resolved."""
        conflicts = self.conflicts()
        for conflict in conflicts:
            if conflict not in self._reported:
                names = ", ".join(
                    f"{base!r} ({_RANK_TEXT[rank]})" for base, rank in conflict
                )
                logger().warning(
                    f"A net has more than one name: {names}. "
                    f"{conflict[0][0]!r} is used."
                )
        self._reported = set(conflicts)

    # -- node helpers ------------------------------------------------------

    @checked
    def _subnetsContainingNode(self : Self, node : NodeItem) -> list[int]:
        """Returns list of subnets that contain the node."""
        subnet_ids = []
        for subnet in self._subnets.values():
            if node in subnet.nodes:
                subnet_ids.append(subnet.id)
        return subnet_ids

    # -- subnet helpers ----------------------------------------------------

    @checked
    def _newSubnet(
        self  : Self,
        nodes : NodeItem | set[NodeItem] | None = None
    ) -> Subnet:
        """Create new subnet, attached to a fresh unresolved net."""
        if isinstance(nodes, NodeItem):
            nodes = {nodes}
        subnet = Subnet(id=self._subnet_id)
        self._subnet_id += 1
        if subnet.id is None:
            raise ValueError("Subnet ID is None")
        self._subnets[subnet.id] = subnet
        if nodes:
            self._addNodesToSubnet(subnet, nodes)
        # Every subnet must always belong to exactly one net. Start it off in
        # its own unresolved net, keyed by subnet id; later resolution may
        # migrate it into a named net.
        net = Net(name=None, suffix=None)
        if subnet.id is None:
            raise ValueError("Subnet ID is None")
        self._nets[subnet.id] = net
        self._attachSubnetToNet(subnet, net)
        return subnet

    @checked
    def _removeSubnet(self : Self, subnet : Subnet) -> None:
        """Drop a subnet entirely (detach from its net, drop from index)."""
        net_removed = subnet.net is not None and len(subnet.net.subnets) <= 1
        self._detachSubnetFromNet(subnet)
        if subnet.id is None:
            raise ValueError("Subnet ID is None")
        self._subnets.pop(subnet.id, None)
        if net_removed:
            self._scene.netlistChanged.emit()

    @checked
    def _addNodesToSubnet(
        self   : Self,
        subnet : Subnet,
        nodes  : NodeItem | set[NodeItem]
    ) -> None:
        if isinstance(nodes, NodeItem):
            nodes = {nodes}
        subnet.nodes |= nodes
        for node in nodes:
            if subnet.id is None:
                raise ValueError("Subnet ID is None")
            self._node2subnet[node] = subnet.id

    @checked
    def _resolveSubnets(
        self    : Self,
        subnets : Subnet | list[Subnet] | set[Subnet]
    ) -> None:
        if isinstance(subnets, Subnet):
            subnet_list = [subnets]
        else:
            subnet_list = list(subnets)
        for subnet in subnet_list:
            self._resolveSubnet(subnet)
        self._refreshSegments(subnet_list)

    @checked
    def _refreshSegments(
        self    : Self,
        subnets : list[Subnet],
    ) -> None:
        seen : set[SegmentItem] = set()
        for subnet in subnets:
            for node in subnet.nodes:
                for seg in self.nodeSegments(node):
                    if seg in seen:
                        continue
                    seen.add(seg)
                    seg.onConnectivityChanged()

    @checked
    def _gatherNames(
        self   : Self,
        subnet : Subnet
    ) -> tuple[list[NetName], set[int]]:
        """The names that things on a subnet give it, the one that wins first,
        and the subnets tapped from it. doc/NET_NAMES.md describes the policy."""
        names  : list[NetName] = []
        tapped : set[int]      = set()

        def add(rank : NameRank, text : str) -> None:
            if text.strip():
                base, suffix = _netNameAndSuffix(text)
                names.append(NetName(rank, base, suffix, (base, suffix)))

        for label in self.labelsTouchingSubnet(subnet.nodes):
            if label.name() == "Name":
                add(NameRank.LABEL, label.value())
        for node in subnet.nodes:
            owner = node.parentItem()
            # taps (minor end)
            if isinstance(node, TapMinorNodeItem):
                if not isinstance(owner, TapItem):
                    raise ValueError("Bad tap")
                major = self.nodeSubnet(owner.majorNode())
                if major is not None and major.name is not None                 and major.suffix is not None:
                    part = _tapSuffix(owner.suffix())
                    names.append(NetName(
                        NameRank.TAP, major.name, part or None, (major.name, part)
                    ))
            # taps (major end)
            elif isinstance(node, TapMajorNodeItem):
                if not isinstance(owner, TapItem):
                    raise ValueError("Bad tap")
                minor_id = self._node2subnet.get(owner.minorNode())
                if minor_id is not None:
                    tapped.add(minor_id)
            # ports and pins
            elif isinstance(owner, PortItem):
                if (rank := _PORT_RANK.get(owner.direction())) is not None:
                    add(rank, owner.name())
            elif isinstance(owner, BlockPinItem | SymbolPinItem):
                parent = owner.parentItem()
                if not isinstance(parent, PinParent) or not owner.name().strip():
                    continue
                reference = parent.reference() or ""
                base, suffix = _netNameAndSuffix(f"{reference}_{owner.name()}")
                if not reference.strip() or not _netNameAndSuffix(owner.name())[0]:
                    base = ""  # half a name would join unrelated nets
                names.append(NetName(
                    NameRank.PIN, base, suffix, (reference, owner.name())
                ))
        names.sort(key=NetName.sortKey)
        return names, tapped

    @checked
    def _resolveSubnet(
        self   : Self,
        subnet : Subnet,
        trail  : list[int] | None = None
    ) -> None:
        # process recursion trail
        if trail is None:
            trail = []
        if subnet.id in trail:
            return
        if subnet.id is None:
            raise ValueError("Subnet ID is None")
        trail.append(subnet.id)
        # gather names, the one that wins first
        names, tapped_subnets = self._gatherNames(subnet)
        subnet.names    = names
        resolved_name   = next((name.base for name in names if name.base), None)
        resolved_suffix = _commonSuffix([name.suffix for name in names])
        # update subnet, recording previous name and suffix
        old_name      = subnet.name
        old_suffix    = subnet.suffix
        subnet.name   = resolved_name
        subnet.suffix = resolved_suffix
        # propagate to net layer
        if resolved_name != old_name:
            # name change => migrate subnet to a different net
            if resolved_name in self._nets:
                new_net = self._nets[resolved_name]
            else:
                new_net = Net(resolved_name, resolved_suffix)
                net_key = subnet.id if resolved_name is None else resolved_name
                self._nets[net_key] = new_net
            self._detachSubnetFromNet(subnet)
            self._attachSubnetToNet(subnet, new_net)
            self._refreshNet(new_net)
            self._scene.netlistChanged.emit()
        elif old_suffix != resolved_suffix:
            # no name change, suffix change => just refresh the current net
            subnet_net = subnet.net
            if subnet_net is None:
                raise ValueError("Subnet net is None")
            self._refreshNet(subnet_net)
            self._scene.netlistChanged.emit()
        self._report.start()
        # resolve tapped subnets
        for subnet_id in tapped_subnets:
            self._resolveSubnet(self._subnets[subnet_id], trail)

    # -- net helpers -------------------------------------------------------

    @checked
    def _attachSubnetToNet(self : Self, subnet : Subnet, net : Net) -> None:
        subnet.net = net
        if subnet.id is None:
            raise ValueError("Subnet ID is None")
        net.subnets.add(subnet.id)
        net_key = subnet.id if net.name is None else net.name
        self._subnet2net[subnet.id] = net_key

    @checked
    def _detachSubnetFromNet(self : Self, subnet : Subnet) -> None:
        """Remove `subnet` from its current net, deleting the net if empty."""
        if subnet.id is None:
            raise ValueError("Subnet ID is None")
        self._subnet2net.pop(subnet.id)
        if (net := subnet.net) is None:
            raise ValueError("Subnet net is None")
        net.subnets.discard(subnet.id)
        if not net.subnets:
            # remove empty net
            net_key = subnet.id if net.name is None else net.name
            self._nets.pop(net_key)
        else:
            self._refreshNet(net)  # the range may have come from this subnet
        subnet.net = None

    @checked
    def _refreshNet(self : Self, net : Net) -> None:
        """Recompute `net.suffix` from its member subnets.

        The widest vector wins (its span is the bus span, and narrower ones
        are parts of it); else members; else scalar.
        Falls back to None if any member is unresolved.
        """
        suffixes = [self._subnets[sid].suffix for sid in net.subnets]
        if not suffixes or any(s is None for s in suffixes):
            net.suffix = None
            return
        suffixes.sort(key=_suffixOrder)  # so that subnet order does not matter
        if (vec := next((s for s in suffixes if s and ":" in s), None)) is not None:
            net.suffix = vec
        elif all(s == "" for s in suffixes):
            net.suffix = ""
        else:
            net.suffix = next((s for s in suffixes if s != ""), "")

# -- misc helpers ------------------------------------------------------

_TOUCH_EPS = PITCH / 2


# Not @checked: this runs for every pair of a wire and a net label.
def _lineTouches(line : QLineF, point : QPointF) -> bool:
    """Whether a point is on a wire, or beside it by no more than the
    tolerance."""
    eps = _TOUCH_EPS
    x   = point.x()
    y   = point.y()
    x1  = line.x1()
    y1  = line.y1()
    x2  = line.x2()
    y2  = line.y2()
    # Nearly every pair is far apart, so rule those out first. The box is twice
    # as large as it need be, so rounding cannot matter here.
    if x < min(x1, x2) - 2 * eps or x > max(x1, x2) + 2 * eps \
    or y < min(y1, y2) - 2 * eps or y > max(y1, y2) + 2 * eps:
        return False
    dx   = x2 - x1
    dy   = y2 - y1
    len2 = dx * dx + dy * dy
    if len2 == 0.0:
        return (x - x1) ** 2 + (y - y1) ** 2 <= eps * eps
    t = ((x - x1) * dx + (y - y1) * dy) / len2
    if t < 0.0 or t > 1.0:
        return False
    return (x - (x1 + t * dx)) ** 2 + (y - (y1 + t * dy)) ** 2 <= eps * eps


@checked
def _netKindFromSuffix(suffix : str | None) -> NetKind:
    if suffix is None:
        return NetKind.UNRESOLVED
    if ":" in suffix:
        return NetKind.VECTOR
    return NetKind.SCALAR


@checked
def _netNameAndSuffix(full_name : str) -> tuple[str, str]:
    if "[" not in full_name:
        return full_name.replace(" ", ""), ""
    base_name = full_name.split('[')[0].replace(" ", "")
    suffix = full_name.split('[')[1].split(']')[0].replace(" ", "")
    return base_name, suffix


@checked
def _tapSuffix(text : str) -> str:
    """A tap's suffix without its brackets, which are optional: [3] or 3."""
    return text.replace(" ", "").removeprefix("[").removesuffix("]")


@checked
def _suffixOrder(suffix : str) -> tuple[float, str]:
    """Sort key that puts the widest range first. A range whose width is not
    known, as it uses a parameter, goes before one whose width is."""
    if ":" not in suffix:
        return 0.0, suffix
    delta = _rangeDelta(suffix)
    return -float("inf") if delta is None else -float(abs(delta)), suffix


@checked
def _commonSuffix(given : list[str | None]) -> str | None:
    """The suffix that names on one subnet share. None if they disagree, or if
    there are no names. Names that do not say (None) go along with the rest."""
    if not given:
        return None
    suffixes = [suffix for suffix in given if suffix is not None]
    if not suffixes:
        return ""
    if all(":" in suffix for suffix in suffixes):
        return suffixes[0] if _rangesAgree(suffixes) else None
    # all scalar, or all the same member of a bus
    if all(suffix == suffixes[0] for suffix in suffixes):
        return suffixes[0]
    return None


@checked
def _rangeDelta(suffix : str) -> int | None:
    """Left bound minus right bound of a range such as ``7:0``: its width and
    direction. None if the range is malformed, or uses a parameter, whose
    value is not known here."""
    bounds = suffix.split(":")
    if len(bounds) != 2 or not all(bounds):
        return None
    try:
        return evaluate(bounds[0]) - evaluate(bounds[1])
    except ValueError:
        return None


@checked
def _rangesAgree(suffixes : list[str]) -> bool:
    """Whether ranges have the same width and direction. Ranges that cannot
    be evaluated agree only if they are written identically."""
    if all(suffix == suffixes[0] for suffix in suffixes):
        return True
    deltas = [_rangeDelta(suffix) for suffix in suffixes]
    return deltas[0] is not None and all(delta == deltas[0] for delta in deltas)
