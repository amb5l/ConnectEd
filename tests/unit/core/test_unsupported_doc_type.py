"""Unsupported document types refuse creation with their message."""

import pytest

import ConnectEd.domains.hdl.fsm.diagram_doc       as fsm
import ConnectEd.domains.hdl.schematic.diagram_doc as schematic

from ConnectEd.core.session import Session


def test_fsm_type_is_listed_but_unsupported() -> None:
    types = Session().docTypes()
    assert fsm.DOC_TYPE in types, "the type stays listed, so users learn it is planned"
    assert fsm.DOC_TYPE.unsupported == "State Diagrams are not currently supported."
    schematic_type = next(t for t in types if t.cls is schematic.HdlSchematicDiagramDoc)
    assert schematic_type.unsupported is None


def test_new_unsupported_doc_raises_its_message() -> None:
    session = Session()
    with pytest.raises(NotImplementedError, match="State Diagrams are not currently supported"):
        session.new(fsm.DOC_TYPE)
    assert session.openDocs() == []
