"""A symbol definition with pins can be copied and saved (found with review §3 #9)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the item modules)

from PyQt6.QtCore import QByteArray, QRectF, QXmlStreamWriter

from ConnectEd.app        import ConnectEdApp
from ConnectEd.core.types import Edge, EdgeLoc

from ConnectEd.widgets.graphics.items.symbol     import SymbolDefinitionItem
from ConnectEd.widgets.graphics.items.symbol_pin import SymbolPinItem


def _definition() -> SymbolDefinitionItem:
    definition = SymbolDefinitionItem()
    definition.setName("and2")
    definition.setRect(QRectF(0.0, 0.0, 80.0, 60.0))
    for name, loc in (("a", EdgeLoc(Edge.LEFT, 20.0)), ("y", EdgeLoc(Edge.RIGHT, 40.0))):
        pin = SymbolPinItem()
        pin.setName(name)
        pin.setParentItem(definition)
        pin.setLoc(loc)
    return definition


def _pins(definition : SymbolDefinitionItem) -> dict[str, EdgeLoc]:
    return {
        child.name(): child.loc()
        for child in definition.childItems()
        if isinstance(child, SymbolPinItem)
    }


def test_symbol_pin_has_no_free_position_properties(
    connect_ed_app : ConnectEdApp,
) -> None:
    del connect_ed_app
    pin = SymbolPinItem()
    for name in ("X", "Y", "Rotation", "MirrorH", "MirrorV"):
        assert name not in pin.properties, f"{name} cannot be read on an edge-located pin"
    for name in ("Name", "Dir", "Dot", "Clock", "Edge", "Offset"):
        assert name in pin.properties


def test_clone_copies_outline_and_pins(connect_ed_app : ConnectEdApp) -> None:
    del connect_ed_app
    definition = _definition()
    clone = definition.clone()
    assert clone is not definition
    assert clone.name() == "and2"
    assert clone.rect() == QRectF(0.0, 0.0, 80.0, 60.0)
    assert _pins(clone) == _pins(definition)
    assert _pins(clone) == {
        "a" : EdgeLoc(Edge.LEFT, 20.0),
        "y" : EdgeLoc(Edge.RIGHT, 40.0),
    }


def test_symbol_with_pins_serialises(connect_ed_app : ConnectEdApp) -> None:
    del connect_ed_app
    data = QByteArray()
    _definition().toXml(QXmlStreamWriter(data))
    xml = bytes(data.data()).decode("utf-8")
    assert xml.count("<SymbolPin ") == 2
    assert 'Edge="Left" Offset="20"' in xml
    assert 'Edge="Right" Offset="40"' in xml
