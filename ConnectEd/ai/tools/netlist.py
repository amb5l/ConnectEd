"""AI tool that reports a diagram's netlist."""

from __future__ import annotations

from typing import Any

from ...core.check import checked

from ..refs  import RefRegistry
from ..types import ToolEntry

from .params  import _VIEW_PARAM
from .utils   import aitool, toolError, toolOk
from .private import _drawingSceneFromViewRef, _itemKind

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...widgets.window                  import Window
    from ...widgets.graphics.scenes.diagram import DiagramScene


_TOOLS : list[ToolEntry] = []


@aitool(
    description = (
        "Return the netlist of a diagram: its nets, and for each net the "
        "ports and pins it connects, the net labels that name it, and how "
        "many wire junctions and loose wire ends it has. A net with no "
        "name is unresolved: nothing names it yet. Use it to check that "
        "wiring connected what was intended."
    ),
    parameters  = _VIEW_PARAM,
)
@checked
def get_netlist(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    scene, err = _drawingSceneFromViewRef(registry, arguments["view"])
    if scene is None:
        return toolError(err or "Invalid view")
    return toolOk(nets = netlistNets(registry, scene))


def netlistNets(registry : RefRegistry, scene : DiagramScene) -> list[dict[str, Any]]:
    """The nets of ``scene`` in the form get_netlist reports them."""
    from ...widgets.graphics.items.node import FixedNodeItem
    netlist = scene.netlist
    subnets = netlist.subnets()
    nets_out : list[dict[str, Any]] = []
    # Named nets first, by name; then unresolved ones, by id.
    keys = sorted(netlist.nets(), key=lambda key : (isinstance(key, int), str(key)))
    for key in keys:
        net = netlist.nets()[key]
        connections : list[dict[str, Any]] = []
        labels      : list[str]            = []
        free_nodes  = 0
        for subnet_id in sorted(net.subnets):
            subnet = subnets[subnet_id]
            for node in subnet.nodes:
                owner = node.parentItem()
                if not isinstance(node, FixedNodeItem) or owner is None:
                    free_nodes += 1
                    continue
                name, suffix, _type = netlist.nodeNameSuffixType(node)
                connections.append({
                    "item" : registry.issue("item", owner),
                    "kind" : _itemKind(owner),
                    "name" : f"{name}{suffix}",
                })
            for label in netlist.labelsTouchingSubnet(subnet.nodes):
                ref = registry.issue("item", label)
                if ref not in labels:
                    labels.append(ref)
        connections.sort(key=lambda connection : connection["name"])
        nets_out.append({
            "name"        : net.name,
            "suffix"      : net.suffix or "",
            "connections" : connections,
            "labels"      : labels,
            "wire_nodes"  : free_nodes,
        })
    return nets_out
