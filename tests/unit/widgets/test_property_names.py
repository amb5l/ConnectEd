"""A custom property's name must survive saving (review December #37)."""

import json
import pytest

from collections.abc import Iterator
from pathlib         import Path

from PyQt6.QtCore import QPointF, QSizeF

from ConnectEd.app          import ConnectEdApp
from ConnectEd.ai.refs      import RefRegistry
from ConnectEd.ai.tools     import items as items_tools
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import DataKind

from ConnectEd.widgets.dialogs import properties as dialog_module

from ConnectEd.widgets.dialogs.properties  import PropertiesDialog
from ConnectEd.widgets.graphics.properties import propertyNameError

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
from ConnectEd.widgets.dialogs.properties.grid   import property as property_module
from ConnectEd.widgets.graphics.items.rectangle  import RectangleItem

from ConnectEd.widgets.dialogs.properties.grid.property import PropertyDialog

GOOD = ["Vendor", "Part Number", "Größe", "数量", "R1", "a-b.c", "a  b", " a"]
BAD  = ["", "a&b", "2nd", "a:b", "MY_PARAM", "a<b", "-a", ".a", "a/b", "a\tb", "xmlns"]


@pytest.fixture
def doc(connect_ed_app : ConnectEdApp) -> Iterator[HdlSchematicDiagramDoc]:
    del connect_ed_app
    doc = HdlSchematicDiagramDoc("names")
    doc._object.addItems([RectangleItem(QPointF(0, 0), QSizeF(40, 40))])
    yield doc
    releaseUndoStacks(doc)


def _rect(doc : HdlSchematicDiagramDoc) -> RectangleItem:
    return next(i for i in doc._object.items() if isinstance(i, RectangleItem))


def _custom(item : RectangleItem) -> dict[str, str]:
    return {
        name : prop.value(raw=True)
        for name, prop in item.properties.items() if prop.isCustom()
    }


def test_every_good_name_survives_saving(
    doc      : HdlSchematicDiagramDoc,
    tmp_path : Path,
) -> None:
    for name in GOOD:
        assert propertyNameError(name) is None, name
        assert doc._object.addProperty(_rect(doc), name, DataKind.STR, f"<{name}>")
    path = str(tmp_path / "names.sch.hdl.ce")
    assert doc.save(path)
    loaded = HdlSchematicDiagramDoc.load(path)
    assert loaded is not None
    assert _custom(_rect(loaded)) == {name : f"<{name}>" for name in GOOD}


@pytest.mark.parametrize("name", BAD)
def test_a_bad_name_is_refused(doc : HdlSchematicDiagramDoc, name : str) -> None:
    scene, rect = doc._object, _rect(doc)
    assert propertyNameError(name) is not None
    assert scene.addProperty(rect, name, DataKind.STR, "x", undoable=True) is None
    assert rect.propertyAdd(name, DataKind.STR, "x") is None
    prop = scene.addProperty(rect, "Good", DataKind.STR, "x")
    assert prop is not None
    scene.editProperty(rect, prop, name=name, undoable=True)
    assert _custom(rect) == {"Good" : "x"}


def test_the_mcp_tool_says_why(
    doc         : HdlSchematicDiagramDoc,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    rect = _rect(doc)
    monkeypatch.setattr(
        items_tools, "_sceneAndItems", lambda *_: (doc._object, [rect], None)
    )
    result = json.loads(items_tools.set_properties(None, RefRegistry(), {
        "view" : "view:1", "properties" : {"Vendor" : "acme", "MY_PARAM" : "8"},
    }))
    assert result["ok"] is False
    assert "underscore" in result["error"]
    assert _custom(rect) == {}, "nothing was changed"


def test_the_dialogs_stay_open_and_say_why(
    doc         : HdlSchematicDiagramDoc,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    told : list[str] = []

    class _Box:
        @staticmethod
        def warning(_parent : object, _title : str, text : str) -> None:
            told.append(text)

    monkeypatch.setattr(dialog_module, "QMessageBox", _Box)
    monkeypatch.setattr(property_module, "QMessageBox", _Box)
    rect = _rect(doc)
    prop = doc._object.addProperty(rect, "Vendor", DataKind.STR, "acme")
    assert prop is not None

    single = PropertyDialog(prop)
    single._name_edit.setText("a&b")
    single.accept()
    assert single.result() == 0 and len(told) == 1
    single._name_edit.setText("Maker")
    single.accept()
    assert single.result() == 1 and len(told) == 1

    dialog  = PropertiesDialog([rect])
    [store] = dialog._store.values()
    pending = next(p for p in store[rect] if p.obj is prop)
    assert pending.state is not None
    pending.state.name = "2nd"
    dialog.accept()
    assert dialog.result() == 0 and len(told) == 2
    pending.state.name = "Second"
    dialog.accept()
    assert dialog.result() == 1 and len(told) == 2
