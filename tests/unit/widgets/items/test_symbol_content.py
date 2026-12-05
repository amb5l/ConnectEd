"""A symbol keeps its size and the graphics drawn inside it (review §3 #21)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the item modules)

import pytest

from PyQt6.QtCore    import QByteArray, QPointF, QRectF, QXmlStreamReader, QXmlStreamWriter
from PyQt6.QtWidgets import QGraphicsItem

from ConnectEd.app        import ConnectEdApp
from ConnectEd.core.types import Edge, EdgeLoc

from ConnectEd.widgets.graphics.items.ellipse    import EllipseItem
from ConnectEd.widgets.graphics.items.line       import LineItem
from ConnectEd.widgets.graphics.items.polyline   import PolylineItem
from ConnectEd.widgets.graphics.items.rectangle  import RectangleItem
from ConnectEd.widgets.graphics.items.symbol     import SymbolDefinitionItem, \
                                                        SymbolInstanceItem
from ConnectEd.widgets.graphics.items.symbol_pin import SymbolPinItem
from ConnectEd.widgets.graphics.items.text       import TextItem
from ConnectEd.widgets.graphics.scenes.symbol    import SymbolScene

DECORATIONS = (LineItem, RectangleItem, EllipseItem, PolylineItem, TextItem)


def _pin(definition : SymbolDefinitionItem, name : str, loc : EdgeLoc) -> SymbolPinItem:
    pin = SymbolPinItem()
    pin.setName(name)
    pin.setParentItem(definition)
    pin.setLoc(loc)
    return pin


@pytest.fixture
def definition(connect_ed_app : ConnectEdApp) -> SymbolDefinitionItem:
    """An 80 by 60 symbol with two pins and one of each kind of graphic."""
    del connect_ed_app
    definition = SymbolDefinitionItem()
    definition.setName("and2")
    definition.setRect(QRectF(0.0, 0.0, 80.0, 60.0))
    _pin(definition, "a", EdgeLoc(Edge.LEFT, 20.0))
    _pin(definition, "y", EdgeLoc(Edge.RIGHT, 40.0))
    graphics : list[QGraphicsItem] = [
        LineItem(QPointF(10, 10), QPointF(40, 30)),
        RectangleItem(QPointF(20, 20), QPointF(50, 40)),
        EllipseItem(QPointF(30, 10), QPointF(60, 50)),
        PolylineItem(QPointF(10, 50), [QPointF(30, 50), QPointF(40, 30)], fresh=False),
        TextItem("AND", pos=QPointF(5, 5)),
    ]
    for item in graphics:
        item.setParentItem(definition)
    return definition


def _xml(item : SymbolDefinitionItem | SymbolInstanceItem) -> str:
    data = QByteArray()
    item.toXml(QXmlStreamWriter(data))
    return bytes(data.data()).decode("utf-8")


def _load(xml : str) -> SymbolDefinitionItem:
    xr = QXmlStreamReader(xml)
    while not xr.isStartElement():
        xr.readNext()
    loaded = SymbolDefinitionItem.fromXml(xr)
    assert not xr.hasError(), xr.errorString()
    return loaded


def _kinds(item : QGraphicsItem) -> list[str]:
    """The kinds of graphic directly inside an item, in order."""
    return [
        type(child).__name__ for child in item.childItems()
        if type(child) in DECORATIONS
    ]


def _pins(item : QGraphicsItem) -> dict[str, EdgeLoc]:
    return {
        child.name() : child.loc() for child in item.childItems()
        if isinstance(child, SymbolPinItem)
    }


ALL  = ["LineItem", "RectangleItem", "EllipseItem", "PolylineItem", "TextItem"]
PINS = {"a" : EdgeLoc(Edge.LEFT, 20.0), "y" : EdgeLoc(Edge.RIGHT, 40.0)}


def test_decorations_are_the_graphics_and_nothing_else(
    definition : SymbolDefinitionItem,
) -> None:
    assert [type(item).__name__ for item in definition.decorations()] == ALL


def test_the_size_and_the_graphics_are_written(definition : SymbolDefinitionItem) -> None:
    xml = _xml(definition)
    assert 'Width="80"' in xml and 'Height="60"' in xml
    for tag in ("Line", "Rectangle", "Ellipse", "Polyline", "Text"):
        assert xml.count(f"<{tag} ") == 1, tag
    assert xml.count("<SymbolPin ") == 2


def test_a_symbol_comes_back_from_xml_as_it_was_saved(
    definition : SymbolDefinitionItem,
) -> None:
    loaded = _load(_xml(definition))
    assert loaded.rect() == QRectF(0.0, 0.0, 80.0, 60.0)
    assert _pins(loaded) == PINS, "each pin on its edge of the saved outline"
    assert _kinds(loaded) == ALL
    assert _xml(loaded) == _xml(definition)


def test_a_copy_has_the_graphics(definition : SymbolDefinitionItem) -> None:
    """The symbol editor and the library preview both open on a copy."""
    clone = definition.clone()
    assert clone.rect() == definition.rect()
    assert _kinds(clone) == ALL
    assert _xml(clone) == _xml(definition)
    for theirs, ours in zip(clone.decorations(), definition.decorations(), strict=True):
        assert theirs is not ours, "copies, not the definition's own items"
    assert _kinds(definition) == ALL, "which it still has"


def test_an_edited_copy_is_taken_back_whole(definition : SymbolDefinitionItem) -> None:
    """Saving from the symbol editor copies the edited symbol back."""
    edited = definition.clone()
    edited.setRect(QRectF(0.0, 0.0, 120.0, 100.0))
    _pin(edited, "b", EdgeLoc(Edge.LEFT, 80.0))
    for item in edited.decorations():
        if isinstance(item, EllipseItem | TextItem):
            item.setParentItem(None)
    LineItem(QPointF(0, 90), QPointF(120, 90)).setParentItem(edited)

    definition.syncFromDefinition(edited)
    assert definition.rect() == QRectF(0.0, 0.0, 120.0, 100.0)
    assert _pins(definition) == PINS | {"b" : EdgeLoc(Edge.LEFT, 80.0)}
    assert _kinds(definition) == ["LineItem", "RectangleItem", "PolylineItem", "LineItem"]
    assert _xml(definition) == _xml(edited)
    assert definition.name() == "and2"


def test_taking_back_a_copy_leaves_nothing_behind_in_the_scene(
    definition : SymbolDefinitionItem,
) -> None:
    scene = SymbolScene(definition)
    try:
        old = definition.decorations() + [
            child for child in definition.childItems()
            if isinstance(child, SymbolPinItem)
        ]
        definition.syncFromDefinition(definition.clone())
        assert [item for item in old if item.scene() is not None] == []
        assert [i for i in scene.items() if i.parentItem() is None] == [definition]
        assert _kinds(definition) == ALL and _pins(definition) == PINS
    finally:
        scene.undo_stack.clear()


def test_an_instance_takes_the_graphics_and_does_not_save_them(
    definition : SymbolDefinitionItem,
) -> None:
    instance = SymbolInstanceItem()
    instance.syncFromDefinition(definition, inherent=True)
    assert instance.rect() == definition.rect()
    assert _kinds(instance) == ALL
    instance.syncFromDefinition(definition, inherent=True)
    assert _kinds(instance) == ALL, "once, however often it is synchronised"
    xml = _xml(instance)
    assert "Width=" not in xml, "the outline is the definition's"
    for tag in ("Line", "Rectangle", "Ellipse", "Polyline", "Text", "SymbolPin"):
        assert f"<{tag} " not in xml, tag
