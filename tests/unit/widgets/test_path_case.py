"""File names keep their case, and paths are compared as the file system
does (review December #64)."""

import os
import pytest

from pathlib import Path

from ConnectEd.app           import ConnectEdApp
from ConnectEd.core.settings import Settings
from ConnectEd.core.utils    import cleanPath, diskPath, samePath

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc


NAME = "MyDesign.sch.hdl.ce"

_ignores_case = pytest.mark.skipif(
    os.path.normcase("A") == "A", reason="paths are case sensitive here"
)


@pytest.fixture
def path(connect_ed_app : ConnectEdApp, tmp_path : Path) -> str:
    """A saved diagram whose name has capitals."""
    path = str(tmp_path / NAME)
    doc = HdlSchematicDiagramDoc("case")
    assert doc.save(path)
    assert doc.path() == path
    return path


def test_a_new_file_keeps_its_case(path : str) -> None:
    assert os.listdir(os.path.dirname(path)) == [NAME]


def test_paths_are_cleaned_and_compared(tmp_path : Path) -> None:
    path = str(tmp_path / NAME)
    messy = os.path.join(str(tmp_path), "x", "..", NAME)
    assert cleanPath(messy) == path
    assert samePath(messy, path)
    assert not samePath(path, str(tmp_path / "other.ce"))
    assert not samePath("", ""), "documents never saved are not the same file"
    assert diskPath(path) == path, "a file that does not exist"


@_ignores_case
def test_opening_in_another_case_keeps_the_name_on_disk(path : str) -> None:
    """Recent files were stored in lower case by earlier versions."""
    loaded = HdlSchematicDiagramDoc.load(path.lower())
    assert loaded is not None
    assert os.path.basename(loaded.path()) == NAME
    assert loaded.save()
    assert os.listdir(os.path.dirname(path)) == [NAME]


@_ignores_case
def test_an_open_document_is_found_in_any_case(
    connect_ed_app : ConnectEdApp,
    path           : str,
) -> None:
    session = connect_ed_app.session()
    doc = session.load(path)
    assert doc is not None
    assert session.load(path.upper()) is doc


@_ignores_case
def test_recent_files_list_a_file_once() -> None:
    settings = Settings()
    settings.addMRU("C:\\work\\mydesign.ce")
    settings.addMRU("C:\\work\\other.ce")
    settings.addMRU("C:\\work\\MyDesign.ce")
    assert settings.getMRU() == ["C:\\work\\MyDesign.ce", "C:\\work\\other.ce"]
