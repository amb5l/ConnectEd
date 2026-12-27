"""A diagram that holds a tap can be saved and loaded again."""

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QXmlStreamReader, QXmlStreamWriter

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.tap       import TapItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene


@pytest.fixture
def scene(connect_ed_app : ConnectEdApp) -> Iterator[DiagramScene]:
    scene = DiagramScene(fresh=False)
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()


def _reload(scene : DiagramScene) -> DiagramScene:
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
    return loaded


def _tappedBus(scene : DiagramScene, *suffixes : str, bus : str = "data[7:0]") -> list[TapItem]:
    """A bus from a port, with a wired tap for each suffix."""
    port = PortItem()
    port.setName(bus)
    scene.addItems([port], undoable=True)
    scene.addSegment(port.node(), QPointF(0, 1000), undoable=True)
    taps : list[TapItem] = []
    for index, suffix in enumerate(suffixes):
        tap = TapItem(QPointF(0, 100 * (index + 1)))
        tap.setSuffix(suffix)
        scene.addItems([tap], undoable=True)
        end = tap.minorNode().scenePos() + QPointF(100, 0)
        scene.addSegment(tap.minorNode(), end, undoable=True)
        taps.append(tap)
    return taps


def _nets(scene : DiagramScene) -> list[tuple[str | None, str | None, list[str]]]:
    """Each net's name and range, and the parts of it that its wires carry."""
    return [
        (net.name, net.suffix, sorted(
            str(scene.netlist.subnets()[id].suffix) for id in net.subnets
        ))
        for net in scene.netlist.nets().values()
    ]


def test_tap_survives_save_and_load(scene : DiagramScene) -> None:
    tap = TapItem(QPointF(700, 300))
    tap.setSuffix("[3]")
    scene.addItems([tap], undoable=True)
    loaded = _reload(scene)
    taps = [item for item in loaded.items() if isinstance(item, TapItem)]
    assert len(taps) == 1
    assert taps[0].suffix() == "[3]"
    assert taps[0].scenePos() == QPointF(700, 300)


def test_tap_keeps_its_suffix_label(scene : DiagramScene) -> None:
    """It was lost on load (review December #46)."""
    tap = TapItem(QPointF(700, 300))
    tap.setSuffix("[3]")
    (label,) = tap.labelItems()
    label.setPos(20, 30)
    scene.addItems([tap], undoable=True)
    (loaded,) = [item for item in _reload(scene).items() if isinstance(item, TapItem)]
    (copy,) = loaded.labelItems()
    assert copy.pos() == QPointF(20, 30)
    assert copy.cleat() == label.cleat()
    assert copy.property().value() == "[3]"


def test_taps_name_the_bits_they_take_out(
    scene : DiagramScene, caplog : pytest.LogCaptureFixture
) -> None:
    """Both were plain data (review December #46)."""
    _tappedBus(scene, "[3]", "4", " [6:5] ")
    expected = [("data", "7:0", ["3", "4", "6:5", "7:0"])]
    assert _nets(scene) == expected
    caplog.clear()
    assert _nets(_reload(scene)) == expected
    assert [record.message for record in caplog.records] == [], "all of it is read back"


def test_changing_a_suffix_renames_the_wire(scene : DiagramScene) -> None:
    (tap,) = _tappedBus(scene, "[3]")
    tap.setSuffix("[5]")
    assert _nets(scene) == [("data", "7:0", ["5", "7:0"])]


@pytest.mark.parametrize(("bus", "suffix"), [
    ("data[7:0]",       "[3:0]"),
    ("data[31:0]",      "[15:8]"),
    ("data[0:7]",       "[0:3]"),
    ("data[WIDTH-1:0]", "[3:0]"),
])
def test_a_tapped_range_does_not_narrow_the_bus(
    scene : DiagramScene, bus : str, suffix : str
) -> None:
    _tappedBus(scene, suffix, bus=bus)
    ((name, whole, _parts),) = _nets(scene)
    assert f"{name}[{whole}]" == bus


@pytest.mark.parametrize(("label", "part"), [("data[3]", "3"), ("data[6:5]", "6:5"), ("data", "")])
def test_a_label_says_which_bits_when_the_tap_does_not(
    scene : DiagramScene, label : str, part : str
) -> None:
    """The range of the whole bus became unresolved."""
    (tap,) = _tappedBus(scene, "")
    assert _nets(scene) == [("data", "7:0", ["", "7:0"])]
    pos = tap.minorNode().scenePos() + QPointF(50, 0)
    scene.addItems([NetLabelItem(name="Name", value=label, pos=pos)], undoable=True)
    expected = [("data", "7:0", sorted([part, "7:0"]))]
    assert _nets(scene) == expected
    assert _nets(_reload(scene)) == expected


def test_a_label_that_contradicts_the_tap_is_unresolved(scene : DiagramScene) -> None:
    (tap,) = _tappedBus(scene, "[4]")
    pos = tap.minorNode().scenePos() + QPointF(50, 0)
    scene.addItems([NetLabelItem(name="Name", value="data[3]", pos=pos)], undoable=True)
    assert _nets(scene) == [("data", None, ["7:0", "None"])]
