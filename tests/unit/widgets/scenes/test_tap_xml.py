"""A diagram that holds a tap can be saved and loaded again."""

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QXmlStreamReader, QXmlStreamWriter

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.tap      import TapItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene


@pytest.fixture
def scene(connect_ed_app : ConnectEdApp) -> Iterator[DiagramScene]:
    scene = DiagramScene(fresh=False)
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()


def test_tap_survives_save_and_load(scene : DiagramScene) -> None:
    tap = TapItem(QPointF(700, 300))
    tap.setSuffix("[3]")
    scene.addItems([tap], undoable=True)

    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    xw = QXmlStreamWriter(buffer)
    xw.writeStartDocument()
    scene.toXml(xw)  # raised ValueError: Unsupported type: TapHandleId
    xw.writeEndDocument()

    xr = QXmlStreamReader(buffer.data())
    while not xr.isStartElement():
        xr.readNext()
    loaded = DiagramScene.fromXml(xr)
    assert not xr.hasError(), xr.errorString()
    taps = [item for item in loaded.items() if isinstance(item, TapItem)]
    assert len(taps) == 1
    assert taps[0].suffix() == "[3]"
    assert taps[0].scenePos() == QPointF(700, 300)
