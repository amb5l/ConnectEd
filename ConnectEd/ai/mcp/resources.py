"""MCP resources: what a client can attach as context without calling a tool.

Each open document offers its saved form as XML and, if it is a diagram, its
netlist as JSON. Everything here touches Qt objects, so it runs on the GUI
thread (through ``GuiBridge.run``).
"""

from __future__ import annotations

import json
import re

from typing      import Any
from dataclasses import dataclass

from ...core.xml import xmlText

from ..refs import RefRegistry

from ..tools.netlist import netlistNets

SCHEME = "connected"

_URI = re.compile(rf"^{SCHEME}://doc/(\d+)/(xml|netlist)$")


@dataclass
class ResourceInfo:
    uri         : str
    name        : str
    description : str
    mime_type   : str


def _diagramScene(doc : Any) -> Any | None:
    from ...widgets.graphics.scenes.diagram import DiagramScene
    scene = getattr(doc, "_object", None)
    return scene if isinstance(scene, DiagramScene) else None


def listResources(registry : RefRegistry) -> list[ResourceInfo]:
    from ...app import session
    resources : list[ResourceInfo] = []
    for doc in session().openDocs():
        number = registry.issue("doc", doc).split(":", 1)[1]
        resources.append(ResourceInfo(
            uri         = f"{SCHEME}://doc/{number}/xml",
            name        = f"{doc.name()} (XML)",
            description = f"The document '{doc.name()}' as it would be saved.",
            mime_type   = "application/xml",
        ))
        if _diagramScene(doc) is not None:
            resources.append(ResourceInfo(
                uri         = f"{SCHEME}://doc/{number}/netlist",
                name        = f"{doc.name()} (netlist)",
                description = (
                    f"The nets of '{doc.name()}' with the ports and pins "
                    "each connects."
                ),
                mime_type   = "application/json",
            ))
    return resources


def readResource(registry : RefRegistry, uri : str) -> tuple[str, str]:
    """The MIME type and text of a resource. Raises ``ValueError`` if unknown."""
    from ...app import session
    if (match := _URI.match(uri)) is None:
        raise ValueError(f"Unknown resource: {uri}")
    doc = registry.resolve(f"doc:{match.group(1)}", kind="doc")
    if doc is None or doc not in session().openDocs():
        raise ValueError(f"The document of {uri} is not open")
    if match.group(2) == "xml":
        return "application/xml", xmlText(doc)
    if (scene := _diagramScene(doc)) is None:
        raise ValueError(f"The document of {uri} has no netlist")
    nets = netlistNets(registry, scene)
    return "application/json", json.dumps({"nets" : nets}, indent=2)
