"""Save As onto a file that is open as another document is refused
(review December #63)."""

import json
import os
import pytest

from types   import SimpleNamespace
from pathlib import Path

from ConnectEd.app      import ConnectEdApp
from ConnectEd.ai.refs  import RefRegistry
from ConnectEd.ai.tools import document
from ConnectEd.core.doc import Doc

from ConnectEd.widgets.window.navigator import api

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc


@pytest.fixture
def docs(connect_ed_app : ConnectEdApp, tmp_path : Path) -> tuple[Doc, Doc, str]:
    """Two open documents, the first saved at the path."""
    session  = connect_ed_app.session()
    doc_type = next(t for t in session.docTypes() if t.cls is HdlSchematicDiagramDoc)
    first, second = session.new(doc_type), session.new(doc_type)
    path = str(tmp_path / "Top.sch.hdl.ce")
    assert session.saveAs(first, path)
    return first, second, path


def _contents(path : str) -> bytes:
    return Path(path).read_bytes()


def test_only_the_document_itself_may_save_there(
    connect_ed_app : ConnectEdApp,
    docs           : tuple[Doc, Doc, str],
) -> None:
    session = connect_ed_app.session()
    first, second, path = docs
    before = _contents(path)
    assert not session.saveAs(second, path)
    assert not session.saveAs(second, os.path.normcase(path))
    assert _contents(path) == before
    assert second.path() == ""
    assert session.saveAs(first, path), "onto its own file"

    session.close(first)
    assert session.saveAs(second, path), "no longer open"


def test_the_user_is_told_which_document_has_the_file(
    docs        : tuple[Doc, Doc, str],
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    first, second, path = docs
    told : list[str] = []
    monkeypatch.setattr(api, "window", lambda: None)
    monkeypatch.setattr(
        api, "QMessageBox",
        SimpleNamespace(warning=lambda _parent, _title, text: told.append(text)),
    )
    api.NavigatorApiMixin().docSaveAs(second, path)
    assert len(told) == 1
    assert f"is open as '{first.name()}'" in told[0]


def test_the_mcp_tool_says_why(
    docs        : tuple[Doc, Doc, str],
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    first, second, path = docs
    monkeypatch.setattr(document, "_docFromRef", lambda *_: (second, None))
    monkeypatch.setattr(
        document, "confirmDestructive", lambda *_: pytest.fail("nothing to confirm")
    )
    result = json.loads(document.save_document(
        None, RefRegistry(), {"document" : "doc:2", "path" : path}
    ))
    assert result["ok"] is False
    assert f"open as another document, '{first.name()}'" in result["error"]
