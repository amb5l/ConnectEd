from collections.abc import Iterator

from ...core.args import knownArgs

from ..types    import ToolEntry, ToolSpec

from .utils     import callTool
from .get       import _TOOLS as _GET_TOOLS
from .block     import _TOOLS as _BLOCK_TOOLS
from .block_pin import _TOOLS as _BLOCK_PIN_TOOLS
from .conn      import _TOOLS as _CONN_TOOLS
from .text      import _TOOLS as _TEXT_TOOLS
from .place     import _TOOLS as _PLACE_TOOLS
from .items     import _TOOLS as _ITEMS_TOOLS
from .netlist   import _TOOLS as _NETLIST_TOOLS
from .document  import _TOOLS as _DOCUMENT_TOOLS
from .dev       import _TOOLS as _DEV_TOOLS

# Aggregate tool modules here (each module defines _TOOLS and registers via @aitool).
_TOOLS : list[ToolEntry] = []

_TOOLS.extend(_GET_TOOLS)
_TOOLS.extend(_BLOCK_TOOLS)
_TOOLS.extend(_BLOCK_PIN_TOOLS)
_TOOLS.extend(_CONN_TOOLS)
_TOOLS.extend(_TEXT_TOOLS)
_TOOLS.extend(_PLACE_TOOLS)
_TOOLS.extend(_ITEMS_TOOLS)
_TOOLS.extend(_NETLIST_TOOLS)
_TOOLS.extend(_DOCUMENT_TOOLS)
_TOOLS.extend(_DEV_TOOLS)


def availableTools() -> list[ToolEntry]:
    """The tools on offer: developer tools only in developer mode (--dev)."""
    dev = bool(knownArgs().dev)
    return [entry for entry in _TOOLS if dev or not entry.dev]


def allToolSpecs() -> Iterator[ToolSpec]:
    for entry in availableTools():
        yield entry.spec


def destructiveToolNames() -> frozenset[str]:
    return frozenset(
        entry.spec.name
        for entry in availableTools()
        if entry.destructive
    )


def writeToolNames() -> frozenset[str]:
    return frozenset(
        entry.spec.name
        for entry in availableTools()
        if entry.write
    )


def readOnlyToolNames() -> frozenset[str]:
    """Tools that change nothing: no document, and nothing the user sees."""
    return frozenset(
        entry.spec.name
        for entry in availableTools()
        if not (entry.write or entry.ui or entry.destructive)
    )


__all__ = [
    "allToolSpecs",
    "availableTools",
    "callTool",
    "destructiveToolNames",
    "readOnlyToolNames",
    "writeToolNames",
]
