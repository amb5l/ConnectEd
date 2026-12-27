"""Placed instances follow their symbol when it is committed, and keep their
wires by pin name (review §3 #30)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the item modules)

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QPointF, QRectF

from ConnectEd.app        import ConnectEdApp
from ConnectEd.core.types import Edge, EdgeLoc

from ConnectEd.widgets.graphics.items.line       import LineItem
from ConnectEd.widgets.graphics.items.port       import PortItem
from ConnectEd.widgets.graphics.items.segment    import SegmentItem
from ConnectEd.widgets.graphics.items.symbol     import SymbolDefinitionItem, \
                                                        SymbolInstanceItem
from ConnectEd.widgets.graphics.items.symbol_pin import SymbolPinItem
from ConnectEd.widgets.graphics.scenes.diagram   import DiagramScene
from ConnectEd.widgets.graphics.scenes.symbol    import SymbolScene


def _pin(parent : SymbolDefinitionItem, name : str, loc : EdgeLoc) -> SymbolPinItem:
    pin = SymbolPinItem()
    pin.setName(name)
    pin.setParentItem(parent)
    pin.setLoc(loc)
    return pin


def _pins(item : SymbolDefinitionItem | SymbolInstanceItem) -> dict[str, SymbolPinItem]:
    return {
        child.name() : child for child in item.childItems()
        if isinstance(child, SymbolPinItem)
    }


@pytest.fixture
def scene(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[DiagramScene]:
    """A diagram with symbol and2 (pins a and b on the left, y on the right),
    two instances of it, and a port wired to each pin of the first."""
    del connect_ed_app
    scene = DiagramScene(fresh=False)
    definition = SymbolDefinitionItem()
    definition.setName("and2")
    definition.setRect(QRectF(0.0, 0.0, 80.0, 60.0))
    _pin(definition, "a", EdgeLoc(Edge.LEFT, 20.0))
    _pin(definition, "b", EdgeLoc(Edge.LEFT, 40.0))
    _pin(definition, "y", EdgeLoc(Edge.RIGHT, 20.0))
    scene.addSymbol(definition)
    for pos in ((300.0, 200.0), (300.0, 500.0)):
        instance = SymbolInstanceItem()
        instance.syncFromDefinition(definition, inherent=True)
        scene.addItem(instance)
        instance.setPos(*pos)
    for name in ("a", "b", "y"):
        node = _pins(_instances(scene)[0])[name].node()
        port = PortItem()
        port.setName(f"p_{name}")
        scene.addItem(port)
        x = 100.0 if name != "y" else 600.0
        port.setPos(x, node.scenePos().y())
        scene.addSegment(port.node(), node, undoable=True)
    scene.clearSelection()
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()
    assert qt_exceptions == []


def _instances(scene : DiagramScene) -> list[SymbolInstanceItem]:
    found = [item for item in scene.items() if isinstance(item, SymbolInstanceItem)]
    return sorted(found, key = lambda item : item.pos().y())


def _port(scene : DiagramScene, name : str) -> PortItem:
    return next(
        item for item in scene.items()
        if isinstance(item, PortItem) and item.name() == name
    )


def _wire(scene : DiagramScene, name : str) -> SegmentItem:
    """The wire drawn from port p_<name>."""
    (segment,) = _port(scene, f"p_{name}").node().segments()
    return segment


def _far_end(scene : DiagramScene, name : str) -> QPointF:
    """Where the wire from port p_<name> ends, away from the port."""
    line = _wire(scene, name).sceneLine()
    port = _port(scene, f"p_{name}").node().scenePos()
    return line.p2() if line.p1() == port else line.p1()


def _commit(scene : DiagramScene, edit : object) -> SymbolDefinitionItem:
    """Edit and2 in a symbol editor scene and commit it to the diagram."""
    symbol = scene.getSymbols()["and2"]
    editor = SymbolScene.forEditing(symbol)
    try:
        edited = editor.symbol()
        assert edited is not None
        assert callable(edit)
        edit(editor, edited)
        scene.commitSymbol(symbol, editor)
    finally:
        editor.undo_stack.clear()
    return symbol


def test_instances_take_the_new_outline_pins_and_graphics(scene : DiagramScene) -> None:
    def edit(editor : SymbolScene, edited : SymbolDefinitionItem) -> None:
        edited.setRect(QRectF(0.0, 0.0, 120.0, 100.0))
        _pin(edited, "c", EdgeLoc(Edge.LEFT, 80.0))
        editor.addItems([LineItem(QPointF(10, 10), QPointF(40, 30))], undoable=True)

    symbol = _commit(scene, edit)
    for instance in _instances(scene):
        assert instance.rect() == QRectF(0.0, 0.0, 120.0, 100.0)
        assert sorted(_pins(instance)) == ["a", "b", "c", "y"]
        assert {n : p.loc() for n, p in _pins(instance).items()} \
            == {n : p.loc() for n, p in _pins(symbol).items()}
        assert [type(i).__name__ for i in instance.decorations()] == ["LineItem"]
        assert instance.definition() is symbol


def test_a_pin_that_is_kept_is_the_same_pin_and_keeps_its_wire(
    scene : DiagramScene,
) -> None:
    first  = _instances(scene)[0]
    before = _pins(first)
    ends   = {name : _far_end(scene, name) for name in "aby"}

    _commit(scene, lambda editor, edited : edited.setVhdlLibrary("unisim"))
    after = _pins(first)
    for name in "aby":
        assert after[name] is before[name], "updated in place, not replaced"
        assert _wire(scene, name) in after[name].node().segments()
        assert _far_end(scene, name) == ends[name] == after[name].node().scenePos()


def test_a_wire_follows_a_pin_that_moved(scene : DiagramScene) -> None:
    first = _instances(scene)[0]

    def edit(editor : SymbolScene, edited : SymbolDefinitionItem) -> None:
        _pins(edited)["b"].setLoc(EdgeLoc(Edge.LEFT, 50.0))

    _commit(scene, edit)
    pin = _pins(first)["b"]
    assert pin.loc() == EdgeLoc(Edge.LEFT, 50.0)
    assert pin.node().scenePos().y() == 250.0
    assert _wire(scene, "b") in pin.node().segments(), "still connected"
    assert _far_end(scene, "b") == pin.node().scenePos(), "and drawn to the pin"


def test_a_wire_on_a_pin_that_is_gone_is_left_dangling(scene : DiagramScene) -> None:
    first = _instances(scene)[0]
    gone  = _pins(first)["y"]
    where = gone.node().scenePos()
    wire  = _wire(scene, "y")

    def edit(editor : SymbolScene, edited : SymbolDefinitionItem) -> None:
        pin = _pins(edited)["y"]
        pin.setParentItem(None)
        editor.removeItem(pin)

    _commit(scene, edit)
    assert sorted(_pins(first)) == ["a", "b"]
    assert gone.scene() is None
    assert wire.scene() is scene, "the wire stays"
    assert _far_end(scene, "y") == where, "ending where the pin was"
    assert wire not in gone.node().segments()
    # the other wires are untouched
    for name in "ab":
        assert _wire(scene, name) in _pins(first)[name].node().segments()


def test_a_renamed_pin_is_a_different_pin(scene : DiagramScene) -> None:
    """Wires are carried over by name: the old name is gone, the new one new."""
    first = _instances(scene)[0]
    where = _pins(first)["a"].node().scenePos()

    _commit(scene, lambda editor, edited : _pins(edited)["a"].setName("enable"))
    assert sorted(_pins(first)) == ["b", "enable", "y"]
    assert _far_end(scene, "a") == where
    assert _pins(first)["enable"].node().segments() == []


def test_undo_still_works_after_a_refresh(scene : DiagramScene) -> None:
    """The wires were drawn with undoable commands before the commit."""
    def edit(editor : SymbolScene, edited : SymbolDefinitionItem) -> None:
        _pins(edited)["b"].setLoc(EdgeLoc(Edge.LEFT, 50.0))

    _commit(scene, edit)
    wires = len([i for i in scene.items() if isinstance(i, SegmentItem)])
    scene.undo()   # the wire to y
    scene.undo()   # the wire to b
    assert len([i for i in scene.items() if isinstance(i, SegmentItem)]) == wires - 2
    scene.redo()
    scene.redo()
    first = _instances(scene)[0]
    assert _wire(scene, "b") in _pins(first)["b"].node().segments()
    assert _far_end(scene, "b") == _pins(first)["b"].node().scenePos()


def _drawn(scene : DiagramScene) -> int:
    """How many wires are drawn. A link between touching pins is hidden."""
    return sum(
        isinstance(item, SegmentItem) and item.isVisible() for item in scene.items()
    )


def _touch(scene : DiagramScene, name : str) -> PortItem:
    """A port put directly on a pin of the second instance, which has no wires."""
    node = _pins(_instances(scene)[1])[name].node()
    port = PortItem()
    port.setName(f"t_{name}")
    port.setPos(node.scenePos())
    scene.addItems([port], undoable=True)
    assert scene.netlist.hasSegment(port.node(), node), "connected (#42)"
    return port


@pytest.mark.parametrize("gone", [False, True], ids=["moved", "removed"])
def test_a_pin_that_leaves_one_it_was_on_is_disconnected(
    scene : DiagramScene, gone : bool
) -> None:
    """Pins on each other are connected only while they touch (review December
    #42). One that the edit leaves alone stays connected."""
    left, kept = _touch(scene, "b"), _touch(scene, "a")
    pins  = _pins(_instances(scene)[1])
    wires = _drawn(scene)

    def edit(editor : SymbolScene, edited : SymbolDefinitionItem) -> None:
        pin = _pins(edited)["b"]
        if gone:
            pin.setParentItem(None)
            editor.removeItem(pin)
        else:
            pin.setLoc(EdgeLoc(Edge.LEFT, 50.0))

    _commit(scene, edit)
    assert left.node().degree() == 0
    assert pins["b"].node().degree() == 0
    assert scene.netlist.hasSegment(kept.node(), pins["a"].node())
    assert _drawn(scene) == wires, "no wire is drawn in its place"
