"""Marking ports and pins no connect, from their menus."""

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from types           import SimpleNamespace
from collections.abc import Iterator

from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QXmlStreamReader, \
                         QXmlStreamWriter
from PyQt6.QtGui  import QAction

from ConnectEd.app        import ConnectEdApp
from ConnectEd.core.types import Edge, EdgeLoc

from ConnectEd.widgets.graphics.items.block      import BlockItem
from ConnectEd.widgets.graphics.items.block_pin  import BlockPinItem
from ConnectEd.widgets.graphics.items.gate       import AndGateItem
from ConnectEd.widgets.graphics.items.gate_pin   import GatePinItem
from ConnectEd.widgets.graphics.items.node       import NodeState
from ConnectEd.widgets.graphics.items.port       import PortItem
from ConnectEd.widgets.graphics.items.symbol     import SymbolDefinitionItem, \
                                                        SymbolInstanceItem
from ConnectEd.widgets.graphics.items.symbol_pin import SymbolPinItem
from ConnectEd.widgets.graphics.scenes.diagram   import DiagramScene
from ConnectEd.widgets.graphics.scenes.symbol    import SymbolScene
from ConnectEd.widgets.graphics.views.diagram    import DiagramView
from ConnectEd.widgets.graphics.views.symbol     import SymbolView

from ConnectEd.widgets.graphics.views.diagram.state import base

Pin = PortItem | BlockPinItem | SymbolPinItem


@pytest.fixture
def views(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    monkeypatch    : pytest.MonkeyPatch
) -> Iterator[list[DiagramView]]:
    """Views to be cleared away after the test."""
    status = SimpleNamespace(setText=lambda _text: None)
    window = SimpleNamespace(
        statusBar=lambda: SimpleNamespace(status=status, xy=status, zoom=status)
    )
    monkeypatch.setattr(base, "window", lambda: window)
    made : list[DiagramView] = []
    yield made
    for view in made:
        scene = view.scene()
        assert isinstance(scene, DiagramScene)
        view.setScene(None)
        scene.undo_stack.clear()
    assert qt_exceptions == []


def _show(views : list[DiagramView], kind : str) -> tuple[DiagramView, Pin]:
    """A view of a port, or of a block or symbol with a pin."""
    pin : Pin
    if kind == "symbol pin":
        outline = SymbolDefinitionItem()
        pin     = SymbolPinItem(outline)
        pin.setLoc(EdgeLoc(Edge.LEFT, 10.0))
        view : DiagramView = SymbolView(SymbolScene(outline))
    else:
        scene = DiagramScene()
        if kind == "port":
            pin = PortItem()
            scene.addItem(pin)
        else:
            block = BlockItem()
            pin   = BlockPinItem(block)
            pin.setLoc(EdgeLoc(Edge.LEFT, 10.0))
            scene.addItem(block)
        view = DiagramView(scene)
    views.append(view)
    return view, pin


def _action(view : DiagramView, pin : Pin) -> QAction:
    (action,) = [
        entry for entry in pin.ctxMenuItems(view, QPointF())
        if isinstance(entry, QAction) and entry.text() == "No Connect"
    ]
    return action


@pytest.mark.parametrize("kind", ["port", "block pin", "symbol pin"])
def test_menu(views : list[DiagramView], kind : str) -> None:
    view, pin = _show(views, kind)
    scene = view.scene()
    assert isinstance(scene, DiagramScene)
    action = _action(view, pin)
    assert action.isCheckable() and not action.isChecked() and not pin.nc()
    action.trigger()
    assert pin.nc() and _action(view, pin).isChecked()
    assert pin.properties["No Connect"].value() is True
    scene.undo_stack.undo()
    assert not pin.nc() and not _action(view, pin).isChecked()
    scene.undo_stack.redo()
    assert pin.nc()
    _action(view, pin).trigger()
    assert not pin.nc()


def test_placed_symbol_shows_the_definition(views : list[DiagramView]) -> None:
    definition = SymbolDefinitionItem()
    source     = SymbolPinItem(definition)
    source.setLoc(EdgeLoc(Edge.LEFT, 10.0))
    source.setNc(True)
    symbol = SymbolInstanceItem()
    symbol.syncFromDefinition(definition)
    scene = DiagramScene()
    scene.addItem(symbol)
    view = DiagramView(scene)
    views.append(view)
    (pin,) = [c for c in symbol.childItems() if isinstance(c, SymbolPinItem)]
    action = _action(view, pin)
    assert action.isChecked() and not action.isEnabled()
    source.setNc(False)
    symbol.syncFromDefinition(definition)
    assert not _action(view, pin).isChecked()


def test_gate_pins_have_none(connect_ed_app : ConnectEdApp) -> None:
    """They are not saved, so a mark on one would be lost."""
    pins = [c for c in AndGateItem(2).childItems() if isinstance(c, GatePinItem)]
    assert pins
    assert all("No Connect" not in pin.properties for pin in pins)


def test_saved(connect_ed_app : ConnectEdApp) -> None:
    scene = DiagramScene()
    for name, nc in (("a", True), ("b", False)):
        port = PortItem()
        port.setName(name)
        port.setNc(nc)
        scene.addItem(port)
        block = BlockItem()
        pin   = BlockPinItem(block)
        pin.setLoc(EdgeLoc(Edge.LEFT, 10.0))
        pin.setName(name)
        pin.setNc(nc)
        scene.addItem(block)
    buffer = QBuffer()
    assert buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QXmlStreamWriter(buffer)
    writer.writeStartDocument()
    scene.toXml(writer)
    writer.writeEndDocument()
    reader = QXmlStreamReader(buffer.data().data().decode("utf-8"))
    assert reader.readNextStartElement()
    loaded = DiagramScene.fromXml(reader)
    found = {
        (type(item), item.name()) : item.nc() for item in loaded.items()
        if isinstance(item, PortItem | BlockPinItem)
    }
    assert found == {
        (PortItem, "a") : True, (PortItem, "b") : False,
        (BlockPinItem, "a") : True, (BlockPinItem, "b") : False
    }


def _crossed(pin : Pin) -> bool:
    """Whether the cross is what is drawn on the pin's node."""
    scene = pin.scene()
    assert isinstance(scene, DiagramScene)
    cross = scene.resources.path("FixedNode", NodeState.NO_CONNECT)
    pen   = scene.resources.pen("FixedNode", (NodeState.NO_CONNECT, False))
    node  = pin.node()
    return node.path() == cross and node.pen() == pen


@pytest.mark.parametrize("kind", ["port", "block pin", "symbol pin"])
def test_cross(views : list[DiagramView], kind : str) -> None:
    view, pin = _show(views, kind)
    scene = view.scene()
    assert isinstance(scene, DiagramScene)
    assert not _crossed(pin)
    _action(view, pin).trigger()
    assert _crossed(pin)
    scene.undo_stack.undo()
    assert not _crossed(pin)


def test_cross_stays_with_a_wire(views : list[DiagramView]) -> None:
    """So that wiring up a pin marked no connect is noticed."""
    view, pin = _show(views, "port")
    scene = view.scene()
    assert isinstance(scene, DiagramScene)
    pin.setNc(True)
    start = pin.node().scenePos()
    scene.addSegment(start, start + QPointF(50, 0), undoable=True)
    assert pin.node().degree() == 1 and _crossed(pin)
    pin.setNc(False)
    connected = scene.resources.path("FixedNode", NodeState.CONNECTED)
    assert pin.node().path() == connected
    pin.setNc(True)
    scene.undo_stack.undo()
    assert pin.node().degree() == 0 and _crossed(pin)


def test_cross_on_joining_a_scene(connect_ed_app : ConnectEdApp) -> None:
    """As when a file is opened: nothing has been connected."""
    port = PortItem()
    port.setNc(True)
    scene = DiagramScene()
    scene.addItem(port)
    assert _crossed(port)


def test_older_file_opens_without_warnings(
    connect_ed_app : ConnectEdApp, caplog : pytest.LogCaptureFixture
) -> None:
    """One for each pin would fill the log."""
    reader = QXmlStreamReader("""
        <HdlSchematicDiagram Name="sheet" Sheet_Name="A4 (landscape)"
         Sheet_Width="1169" Sheet_Height="827" Margin="10" Border="1">
          <Defaults><Port Comment="" MirrorH="False" MirrorV="False"/></Defaults>
          <Port Name="a" Dir="in" X="10" Y="20" Rotation="0"/>
        </HdlSchematicDiagram>""")
    assert reader.readNextStartElement()
    with caplog.at_level("WARNING", logger="test"):
        loaded = DiagramScene.fromXml(reader)
    (port,) = [item for item in loaded.items() if isinstance(item, PortItem)]
    assert not port.nc()
    assert "No Connect" not in caplog.text


def test_copied(connect_ed_app : ConnectEdApp) -> None:
    port = PortItem()
    port.setNc(True)
    assert port.clone().nc()
