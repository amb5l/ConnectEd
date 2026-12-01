"""Headless (CLI mode) round trip: new diagram, add an item, save, close, load."""

import os

import ConnectEd.scripting as cs

from typing  import Self
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, QSizeF

from integration.scripted import runScript

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc
from ConnectEd.widgets.graphics.items.rectangle  import RectangleItem
from ConnectEd.widgets.graphics.scenes.diagram   import DiagramScene


TEST_DIAGRAM = "test_scripted_cli_diagram"
RECT         = QRectF(QPointF(100, 100), QSizeF(100, 100))


def _sceneRect(item : RectangleItem) -> QRectF:
    return item.mapRectToScene(item.rect())


def _rectangles(scene : DiagramScene) -> list[RectangleItem]:
    return [item for item in scene.items() if isinstance(item, RectangleItem)]


def test(app : cs.App) -> None:
    print("test started")

    assert isinstance(app, cs.App)
    assert app.cli()

    # create a new schematic diagram
    session  = app.session()
    doc_type = next(t for t in session.docTypes() if t.cls is HdlSchematicDiagramDoc)
    doc = session.new(doc_type)
    assert isinstance(doc, HdlSchematicDiagramDoc)
    doc.setName(TEST_DIAGRAM)
    assert doc.name() == TEST_DIAGRAM
    scene = doc._object

    # add a rectangle
    rect = RectangleItem(RECT.topLeft(), RECT.size())
    assert _sceneRect(rect) == RECT
    scene.addItem(rect)
    assert _rectangles(scene) == [rect]

    # save and close
    path = os.path.abspath(f"{TEST_DIAGRAM}{doc_type.fileExt}")
    assert session.saveAs(doc, path)
    assert os.path.exists(path)
    session.close(doc)
    assert session.openDocForPath(path) is None
    del doc, scene, rect

    # load and verify
    loaded = session.load(path)
    assert isinstance(loaded, HdlSchematicDiagramDoc)
    assert loaded.name() == TEST_DIAGRAM
    rects = _rectangles(loaded._object)
    assert len(rects) == 1
    assert _sceneRect(rects[0]) == RECT

    print("test finished")


class TestScriptedCLI:
    def test_scripted_cli(self : Self, tmp_path : Path) -> None:
        runScript(Path(__file__), tmp_path)


if __name__ == "__main__":
    cs.run(test, ["--cli"])
