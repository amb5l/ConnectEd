"""A file may hold things that this version cannot read. Saving over it would
delete them, so the user is told, and asked first (review December #62)."""

import json
import pytest

from typing            import Any
from typing_extensions import override
from types             import SimpleNamespace
from pathlib           import Path

from PyQt6.QtWidgets import QMessageBox

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core         import xml
from ConnectEd.ai.refs      import RefRegistry
from ConnectEd.ai.tools     import document
from ConnectEd.core.doc     import Doc
from ConnectEd.core.session import Session, releaseUndoStacks

from ConnectEd.widgets.window.navigator import api

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
from ConnectEd.domains.hdl.schematic.library_doc import HdlSchematicLibraryDoc

from ConnectEd.widgets.graphics.items.line     import LineItem
from ConnectEd.widgets.graphics.items.port     import PortItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene

EXAMPLE = Path(__file__).parents[3] / "examples" / "jarv" / "jarv_core.sch.hdl.ce"

SHEET = (
    'Name="top" Sheet_Name="A4 (landscape)" Sheet_Width="1169" '
    'Sheet_Height="827" Margin="10" Border="1"'
)
PORT  = '<Port Name="clk" Dir="in" X="10" Y="20"/>'
STATE = '<HdlState Name="idle"><Line X1="0" Y1="0" X2="9" Y2="9"/><Port Name="no"/></HdlState>'


def _file(tmp_path : Path, body : str, root : str = "", after : str = "") -> str:
    path = tmp_path / "top.sch.hdl.ce"
    path.write_text(
        f"<ConnectEd{root}>\n<HdlSchematicDiagram {SHEET}>\n{body}\n"
        f"</HdlSchematicDiagram>\n{after}</ConnectEd>\n",
        encoding="utf-8",
    )
    return str(path)


@pytest.fixture
def session(connect_ed_app : ConnectEdApp) -> Session:
    return connect_ed_app.session()


def _open(session : Session, path : str) -> Doc:
    doc = session.load(path)
    assert isinstance(doc, (HdlSchematicDiagramDoc, HdlSchematicLibraryDoc))
    return doc


def _scene(doc : Doc) -> DiagramScene:
    assert isinstance(doc._object, DiagramScene)
    return doc._object


def _count(doc : Doc, cls : type) -> int:
    return sum(isinstance(item, cls) for item in _scene(doc).items())


def _read(path : str) -> str:
    return Path(path).read_text(encoding="utf-8")


# -- loading ---------------------------------------------------------------

@pytest.mark.parametrize("root", ("", ' Version="1"'), ids=("no version", "version 1"))
def test_a_file_that_is_read_in_full(
    session : Session, tmp_path : Path, root : str
) -> None:
    doc = _open(session, _file(tmp_path, PORT, root))
    assert doc.loadReport() is None and not doc.saveLoses()
    assert session.save(doc)
    assert '<ConnectEd Version="1">' in _read(doc.path())


def test_the_example_is_read_in_full(session : Session) -> None:
    doc = _open(session, str(EXAMPLE))
    assert doc.loadReport() is None
    releaseUndoStacks(doc)


def test_an_unknown_item_is_left_out_with_all_that_is_in_it(
    session : Session, tmp_path : Path
) -> None:
    """What was in it used to be read as items of the diagram."""
    doc = _open(session, _file(tmp_path, STATE + PORT + STATE))
    assert _count(doc, LineItem) == 0
    assert _count(doc, PortItem) == 1, "what follows it is still read"
    report = doc.loadReport()
    assert report is not None
    assert not report.newer and report.unread == {"HdlState" : 2}
    assert "HdlState (x2)" in report.text()


@pytest.mark.parametrize("body, what", (
    ('<Port Name="a" X="0" Y="0"><Halo><Label Name="Name"/></Halo></Port>', "Halo"),
    ('<Port Name="a" X="0" Y="0"><Label Name="Gone"/></Port>', "Gone"),
    ('<Polyline X="0" Y="0"><Segment X="9" Y="0"/><Spline/></Polyline>', "Spline"),
    ('<Polyline X="0" Y="0"><Segment X="9" Y="0" Taper="2"/></Polyline>', "Taper"),
    ('<Netlist><Bundle/></Netlist>', "Bundle"),
    ('<Segment ID1="1" ID2="2"/>', "Segment"),
))
def test_parts_of_items_count_too(
    session : Session, tmp_path : Path, body : str, what : str
) -> None:
    doc = _open(session, _file(tmp_path, body + PORT))
    report = doc.loadReport()
    assert report is not None and what in report.text()
    assert len(report.unread) == 1
    assert any(
        isinstance(item, PortItem) and item.name() == "clk"
        for item in _scene(doc).items()
    ), "what follows it is still read"


def test_a_second_document_in_the_file(session : Session, tmp_path : Path) -> None:
    doc = _open(session, _file(tmp_path, PORT, after="<HdlStateDiagram/>\n"))
    report = doc.loadReport()
    assert report is not None and report.unread == {"HdlStateDiagram" : 1}


@pytest.mark.parametrize("version, newer", (("1", False), ("2", True), ("2.0b", True)))
def test_a_file_from_a_newer_version(
    session : Session, tmp_path : Path, version : str, newer : bool
) -> None:
    doc    = _open(session, _file(tmp_path, PORT, f' Version="{version}"'))
    report = doc.loadReport()
    assert (report is not None) == newer
    if report is not None:
        assert report.newer and "newer version" in report.text()


def test_a_diagram_may_have_a_version_property(
    session : Session, tmp_path : Path
) -> None:
    """The format's version is kept apart from the diagram's properties."""
    path = _file(tmp_path, PORT)
    Path(path).write_text(
        _read(path).replace('Name="top"', 'Name="top" Version="rev C"'),
        encoding="utf-8",
    )
    doc = _open(session, path)
    assert doc.loadReport() is None
    assert session.save(doc)
    session.close(doc)
    again = _open(session, path)
    assert _scene(again).properties["Version"].value() == "rev C"
    assert again.loadReport() is None


def test_a_library(session : Session, tmp_path : Path) -> None:
    path = tmp_path / "parts.lib.hdl.ce"
    path.write_text(
        '<ConnectEd>\n<HdlSchematicLibrary name="parts" owner="me">\n'
        "<Footprint/>\n</HdlSchematicLibrary>\n</ConnectEd>\n",
        encoding="utf-8",
    )
    doc    = _open(session, str(path))
    report = doc.loadReport()
    assert doc.name() == "parts" and report is not None
    assert report.unread == {"owner of the library" : 1, "Footprint" : 1}


def test_a_paste_does_not_count_against_a_file(connect_ed_app : ConnectEdApp) -> None:
    xml.noteUnread("Spline")  # nothing is being loaded: logged, and no more
    assert xml._unread.get() is None


# -- saving ----------------------------------------------------------------

@pytest.fixture
def partly_read(session : Session, tmp_path : Path) -> tuple[Doc, str]:
    path = _file(tmp_path, STATE + PORT)
    return _open(session, path), path


def test_the_session_refuses_unless_told(
    session : Session, partly_read : tuple[Doc, str]
) -> None:
    doc, path = partly_read
    before = _read(path)
    assert not session.save(doc)
    assert not session.saveAs(doc, path)
    assert _read(path) == before
    assert session.save(doc, lossy=True)
    assert "HdlState" not in _read(path)
    assert session.save(doc), "there is nothing left to lose"


def test_save_as_keeps_the_file(
    session : Session, partly_read : tuple[Doc, str], tmp_path : Path
) -> None:
    doc, path = partly_read
    before = _read(path)
    other  = str(tmp_path / "other.sch.hdl.ce")
    assert session.saveAs(doc, other)
    assert _read(path) == before
    assert session.save(doc), "its own file now has all that it has"


def test_a_failed_save_still_asks_next_time(
    session     : Session,
    partly_read : tuple[Doc, str],
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    doc, _path = partly_read
    monkeypatch.setattr("ConnectEd.core.doc.saveXml", lambda *_: None)
    assert not session.save(doc, lossy=True)
    assert doc.saveLoses()


class _Navigator(api.NavigatorApiMixin):
    """The part that saves, noting when it would show the Save As dialog."""

    def __init__(self) -> None:
        self.prompted : list[Doc] = []

    @override
    def docSaveAsPrompt(self, doc : Doc) -> None:
        self.prompted.append(doc)


@pytest.mark.parametrize("choice", ("Save As...", "Save Anyway", "Cancel"))
@pytest.mark.parametrize("how", ("save", "save as"))
def test_the_user_is_asked(
    partly_read : tuple[Doc, str],
    monkeypatch : pytest.MonkeyPatch,
    how         : str,
    choice      : str,
) -> None:
    doc, path = partly_read
    before    = _read(path)
    asked : list[str] = []

    def answer(box : QMessageBox) -> int:
        asked.append(box.text())
        default = box.defaultButton()
        assert default is not None and default.text() == "Save As...", "the safe one"
        next(b for b in box.buttons() if b.text().replace("&", "") == choice).click()
        return 0

    monkeypatch.setattr(api, "window", lambda: None)
    monkeypatch.setattr(QMessageBox, "exec", answer)
    nav = _Navigator()

    def save() -> None:
        if how == "save":
            nav.docSave(doc)
        else:
            nav.docSaveAs(doc, path)

    save()
    assert len(asked) == 1 and path in asked[0] and "HdlState" in asked[0]
    assert (_read(path) == before) == (choice != "Save Anyway")
    assert nav.prompted == ([doc] if choice == "Save As..." else [])
    save()
    assert len(asked) == (1 if choice == "Save Anyway" else 2)


def _call(
    tool : Any, monkeypatch : pytest.MonkeyPatch, doc : Doc, **arguments : str
) -> dict[str, Any]:
    monkeypatch.setattr(document, "_docFromRef", lambda *_: (doc, None))
    monkeypatch.setattr(document, "_docViews", lambda *_: [])
    monkeypatch.setattr(document, "_activeDiagramView", lambda *_: (None, None))
    return json.loads(tool(None, RefRegistry(), {"document" : "doc:1", **arguments}))


@pytest.mark.parametrize("allow", (True, False))
@pytest.mark.parametrize("own_path", (True, False))
def test_an_ai_agent_must_ask_too(
    partly_read : tuple[Doc, str],
    monkeypatch : pytest.MonkeyPatch,
    allow       : bool,
    own_path    : bool,
) -> None:
    doc, path = partly_read
    before    = _read(path)
    asked : list[str] = []
    monkeypatch.setattr(
        document, "confirmDestructive",
        lambda _window, text: (asked.append(text), allow)[1],
    )
    monkeypatch.setattr(document, "_docViews", lambda *_: [])
    monkeypatch.setattr(document, "_activeDiagramView", lambda *_: (None, None))
    listed = json.loads(document.list_documents(None, RefRegistry(), {}))
    assert "HdlState" in json.dumps(listed)
    result = _call(
        document.save_document, monkeypatch, doc,
        **({"path" : path} if own_path else {}),
    )
    assert result["ok"] is allow
    assert len(asked) == 1 and "HdlState" in asked[0]
    assert (_read(path) == before) is not allow
    if allow:
        assert "not_read" not in result


# -- opening ---------------------------------------------------------------

@pytest.mark.parametrize("report", (True, False))
def test_the_user_is_told_on_opening(
    session     : Session,
    tmp_path    : Path,
    monkeypatch : pytest.MonkeyPatch,
    report      : bool,
) -> None:
    from ConnectEd.widgets.window import navigator
    told : list[str] = []

    class Nav(api.NavigatorApiMixin):
        _group_items = {}
        _model       = None

        def _addDoc(self, *_) -> None:
            assert told == [], "it is open before the message shows"

    monkeypatch.setattr(navigator, "Navigator", Nav)
    monkeypatch.setattr(api, "window", lambda: None)
    monkeypatch.setattr(
        api, "QMessageBox",
        SimpleNamespace(warning=lambda _parent, _title, text: told.append(text)),
    )
    path = _file(tmp_path, STATE + PORT)
    doc  = Nav().docLoad(path, report=report)
    assert doc is not None and doc in session.openDocs()
    assert len(told) == int(report)
    if report:
        assert path in told[0] and "HdlState" in told[0] and "Save As" in told[0]
