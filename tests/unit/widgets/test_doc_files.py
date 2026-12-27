"""Saving and loading diagram documents: round trip, failed saves, damaged files."""

import pytest

from collections.abc import Iterator
from pathlib         import Path

from PyQt6.QtCore import QPointF, QSizeF

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.session import releaseUndoStacks

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
from ConnectEd.widgets.graphics.items.rectangle  import RectangleItem


_DOCS : list[HdlSchematicDiagramDoc] = []


@pytest.fixture(autouse=True)
def _releaseDocs() -> Iterator[None]:
    # Freeing a scene whose undo stack still holds commands aborts the
    # process (Session.close does this for documents opened through it).
    yield
    while _DOCS:
        releaseUndoStacks(_DOCS.pop())


def _newDoc(with_rects : int = 1) -> HdlSchematicDiagramDoc:
    doc = HdlSchematicDiagramDoc("FileTest")
    _DOCS.append(doc)
    for i in range(with_rects):
        doc._object.addItems(
            [RectangleItem(QPointF(100 + 60 * i, 100), QSizeF(40, 40))],
            undoable = True,
        )
    return doc


def _rects(doc : HdlSchematicDiagramDoc) -> int:
    return sum(isinstance(item, RectangleItem) for item in doc._object.items())


def test_round_trip(connect_ed_app : ConnectEdApp, tmp_path : Path) -> None:
    path = tmp_path / "round_trip.sch.hdl.ce"
    doc = _newDoc(with_rects=3)
    assert doc.isModified()

    assert doc.save(str(path))
    assert not doc.isModified()
    assert not list(tmp_path.glob("*.tmp")), "temporary file left behind"

    loaded = HdlSchematicDiagramDoc.load(str(path))
    assert loaded is not None
    assert loaded.name() == "FileTest"
    assert _rects(loaded) == 3
    assert not loaded.isModified()


def test_failed_save_keeps_file_and_modified_state(
    connect_ed_app : ConnectEdApp,
    tmp_path       : Path,
    monkeypatch    : pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "keep.sch.hdl.ce"
    doc = _newDoc(with_rects=1)
    assert doc.save(str(path))
    before = path.read_bytes()

    doc._object.addItems(
        [RectangleItem(QPointF(300, 300), QSizeF(40, 40))], undoable=True
    )
    assert doc.isModified()

    def _boom(*_args : object) -> None:
        raise RuntimeError("simulated failure while writing")

    monkeypatch.setattr(doc._object, "toXml", _boom)
    assert not doc.save()

    assert path.read_bytes() == before, "existing file was changed by a failed save"
    assert doc.isModified(), "a failed save must not mark the document clean"
    assert list(tmp_path.iterdir()) == [path], "temporary file left behind"


@pytest.mark.parametrize("keep", [0.3, 0.6, 0.9])
def test_truncated_file_is_rejected(
    connect_ed_app : ConnectEdApp,
    tmp_path       : Path,
    keep           : float,
) -> None:
    good = tmp_path / "good.sch.hdl.ce"
    assert _newDoc(with_rects=5).save(str(good))
    data = good.read_bytes()

    bad = tmp_path / "bad.sch.hdl.ce"
    bad.write_bytes(data[: int(len(data) * keep)])

    assert HdlSchematicDiagramDoc.load(str(bad)) is None


def test_session_save_reports_result(
    connect_ed_app : ConnectEdApp,
    tmp_path       : Path,
) -> None:
    session = connect_ed_app.session()
    doc_type = next(t for t in session.docTypes() if t.cls is HdlSchematicDiagramDoc)
    doc = session.new(doc_type)
    assert not session.save(doc), "no path yet: nothing to save to"
    assert session.saveAs(doc, str(tmp_path / "s.sch.hdl.ce"))
    assert session.save(doc)


def test_an_empty_diagram_can_be_reopened(
    connect_ed_app : ConnectEdApp,
    tmp_path       : Path,
) -> None:
    """It was saved without its scene element (review December #33)."""
    path = str(tmp_path / "empty.sch.hdl.ce")
    assert _newDoc(with_rects=0).save(path)
    loaded = HdlSchematicDiagramDoc.load(path)
    assert loaded is not None
    assert loaded.name() == "FileTest"


def test_a_loaded_diagram_reports_its_changes(
    connect_ed_app : ConnectEdApp,
    tmp_path       : Path,
) -> None:
    """Nothing followed a loaded diagram's undo stack (review December #65)."""
    path = str(tmp_path / "loaded.sch.hdl.ce")
    assert _newDoc().save(path)
    loaded = HdlSchematicDiagramDoc.load(path)
    assert loaded is not None
    _DOCS.append(loaded)
    changed : list[object] = []
    connect_ed_app.session().docChanged.connect(changed.append)
    loaded._object.addItems(
        [RectangleItem(QPointF(300, 300), QSizeF(40, 40))], undoable=True
    )
    assert changed == [loaded]
    assert loaded.navDisplayLabel(loaded._object) == "FileTest*"
