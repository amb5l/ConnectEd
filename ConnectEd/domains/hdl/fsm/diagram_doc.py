from __future__ import annotations

from ....core.session import DocType, Session
from ....core.doc     import Doc


class HdlFsmDiagramDoc(Doc):
    """Placeholder: state diagrams are planned (doc/FSM.md), not built. The
    abstract Doc methods are not implemented, so this cannot be instantiated."""
    _XML_TAG = "HdlStateDiagram"


DOC_TYPE = DocType(
    name  = "HDL State Diagram",
    group = "HDL State Diagrams",
    ext   = "fsm.hdl",
    cls   = HdlFsmDiagramDoc,
    unsupported = "State Diagrams are not currently supported.",
)

Session.registerDocType(DOC_TYPE)
