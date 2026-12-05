"""Document tools. Developer mode only until destructive tools can ask first."""

from __future__ import annotations

from typing import Any

from ...core.check import checked

from ..refs  import RefRegistry
from ..types import ToolEntry

from .utils   import aitool, toolError, toolOk
from .private import _activeDiagramView, _viewFields

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...widgets.window import Window


_TOOLS : list[ToolEntry] = []


@aitool(
    description = (
        "Create a new, empty, untitled document and open it. Returns the ref, "
        "kind and name of its diagram view, which becomes the active view."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            "type" : {
                "type"        : "string",
                "description" : (
                    "Document type name. Default: HDL Schematic Diagram."
                ),
            },
        },
    },
    write = True,
    dev   = True,
)
@checked
def new_document(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    from ...app import session
    type_name = arguments.get("type", "HDL Schematic Diagram")
    doc_types = {
        doc_type.name : doc_type
        for doc_type in session().docTypes()
    }
    if (doc_type := doc_types.get(type_name)) is None:
        return toolError(f"type must be one of: {', '.join(doc_types)}")
    # docNew shows a message box for these; a tool call must not block on one.
    if doc_type.unsupported is not None:
        return toolError(doc_type.unsupported)
    before = len(session().openDocs())
    window.navigator().docNew(doc_type)
    if len(session().openDocs()) == before:
        return toolError("No document was created")
    view, err = _activeDiagramView(window)
    if view is None:
        return toolError(f"Document created, but it has no diagram view: {err}")
    return toolOk(**_viewFields(registry, view))
