"""Characters that XML cannot hold do not stop a save (review December #68)."""

import logging

import pytest

from collections.abc import Iterator
from pathlib         import Path

from PyQt6.QtCore    import QPointF, QXmlStreamReader
from PyQt6.QtWidgets import QWidget

from ConnectEd.app import ConnectEdApp

from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import NO_CHANGE, DataKind
from ConnectEd.core.utils   import cleanText
from ConnectEd.core.xml     import copyXml, xmlText

from ConnectEd.ai.tools.utils import parseToolArgs

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
from ConnectEd.domains.hdl.schematic.library_doc import HdlSchematicLibraryDoc
from ConnectEd.widgets.dialogs.components.edit   import StrEditor, TextEditor
from ConnectEd.widgets.dialogs.items.port_pin    import PortPinItemDialog
from ConnectEd.widgets.graphics.items.text       import TextItem

BAD = [
    *(chr(code) for code in range(0x20) if chr(code) not in "\t\n\r"),
    "\ud800", "\udfff", "\ufffe", "\uffff",
]
KEPT = "tab\there\nnext\r é € \x7f \x85 \u2028 \U0001f600"

pytestmark = pytest.mark.usefixtures("connect_ed_app")


@pytest.fixture
def doc() -> Iterator[HdlSchematicDiagramDoc]:
    document = HdlSchematicDiagramDoc("Controls")
    yield document
    releaseUndoStacks(document)


def _texts(document : HdlSchematicDiagramDoc) -> list[str]:
    return [i.text() for i in document._object.items() if isinstance(i, TextItem)]


def test_only_what_xml_cannot_hold_is_removed() -> None:
    for char in BAD:
        assert cleanText(f"a{char}b") == "ab", repr(char)
    assert cleanText(KEPT) == KEPT


def test_every_cleaned_character_can_be_written(doc : HdlSchematicDiagramDoc) -> None:
    """The list matches what Qt refuses: no code in the first 64K is missed."""
    text = "".join(map(chr, range(0x10000)))
    doc._object.propertyAdd("All", DataKind.STR, text)
    reader = QXmlStreamReader(xmlText(doc))
    found  = None
    while not reader.atEnd():
        reader.readNext()
        if reader.isStartElement() and reader.attributes().hasAttribute("All"):
            found = reader.attributes().value("All")
    assert not reader.hasError(), reader.errorString()
    assert found == cleanText(text)


@pytest.mark.parametrize("block", [False, True])
def test_diagram_that_has_one_can_be_saved(
    block    : bool,
    doc      : HdlSchematicDiagramDoc,
    tmp_path : Path,
    caplog   : pytest.LogCaptureFixture,
) -> None:
    item = TextItem("page\x0cone", block=block, pos=QPointF(100, 100))
    doc._object.addItems([item], undoable=True)
    path = str(tmp_path / "controls.sch.hdl.ce")
    with caplog.at_level(logging.WARNING):
        assert doc.save(path)
    assert "'page\\x0cone'" in caplog.text, "the log says which text it was"
    loaded = HdlSchematicDiagramDoc.load(path)
    assert loaded is not None
    assert _texts(loaded) == ["pageone"]
    releaseUndoStacks(loaded)


def test_library_name(tmp_path : Path) -> None:
    library = HdlSchematicLibraryDoc()
    library.setName("my\x0clib")
    path = str(tmp_path / "controls.lib.sch.hdl.ce")
    assert library.save(path)
    loaded = HdlSchematicLibraryDoc.load(path)
    assert loaded is not None and loaded.name() == "mylib"


def test_copy(monkeypatch : pytest.MonkeyPatch) -> None:
    from PyQt6.QtWidgets import QApplication
    from ConnectEd.core.defs import MIME_TYPE
    copied : list[bytes] = []

    class Clipboard:
        def setMimeData(self, data) -> None:
            copied.append(bytes(data.data(MIME_TYPE).data()))

    monkeypatch.setattr(QApplication, "clipboard", Clipboard)
    copyXml([TextItem("page\x0cone")])
    assert len(copied) == 1
    assert b"pageone" in copied[0] and b"</Clipboard>" in copied[0]


@pytest.mark.parametrize("editor_cls", [StrEditor, TextEditor])
def test_editors(editor_cls : type[StrEditor] | type[TextEditor]) -> None:
    editor = editor_cls("same")
    editor.selectAll()
    editor.insertPlainText("a\x0cb\x01") if isinstance(editor, TextEditor) \
        else editor.insert("a\x0cb\x01")
    assert editor.value() == "ab" and editor.text() == "ab"
    editor.setValue("same\x0c")
    assert editor.value() is NO_CHANGE, "nothing visible was changed"


def test_text_block_keeps_its_lines() -> None:
    editor = TextEditor()
    editor.insertPlainText("one\n\x0c\ttwo")
    assert editor.value() == "one\n\ttwo"


def test_port_dialog() -> None:
    dialog = PortPinItemDialog("Port")
    dialog._name_edit.setText("d\x0cata")
    assert dialog.getName() == "data"


def test_rename_in_the_navigator(
    doc            : HdlSchematicDiagramDoc,
    connect_ed_app : ConnectEdApp,
    monkeypatch    : pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QLineEdit
    from ConnectEd.core.doc import DocBinding
    from ConnectEd.widgets.window.navigator import delegate
    from ConnectEd.widgets.window.navigator.types import NavItem, NavModel
    area = SimpleNamespace(onSubWindowsChanged=lambda: None)
    monkeypatch.setattr(delegate, "window", lambda: SimpleNamespace(mdiArea=lambda: area))
    model = NavModel()
    item  = NavItem()
    item.setData(DocBinding(doc, doc._object), Qt.ItemDataRole.UserRole)
    model.appendRow(item)
    parent = QWidget()
    delegate.NavItemDelegate(parent).setModelData(
        QLineEdit("top\x0clevel", parent), model, item.index()
    )
    assert doc.name() == "toplevel"


def test_mcp_arguments() -> None:
    parameters = {
        "properties" : {
            "text"  : {"type" : "string"},
            "items" : {"type" : "array"},
            "props" : {"type" : "object"},
        },
        "required"   : ["text"],
    }
    values, err = parseToolArgs({
        "text"  : "a\x0cb\n",
        "items" : ["c\x01", 3],
        "props" : {"Name" : "d\x1be", "Bold" : True},
    }, parameters)
    assert err is None
    assert values == {
        "text"  : "ab\n",
        "items" : ["c", 3],
        "props" : {"Name" : "de", "Bold" : True},
    }
    _, err = parseToolArgs({"text" : "\x0c"}, parameters)
    assert err is not None and "text is required" in err
