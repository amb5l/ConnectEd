"""Edit > Query lists the properties of the selected items
(review December #58)."""

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from types           import SimpleNamespace
from collections.abc import Callable, Iterator

from PyQt6.QtCore    import Qt, QPointF
from PyQt6.QtWidgets import QAbstractItemView, QGraphicsItem
from PyQt6.QtGui     import QColor, QStandardItem

from ConnectEd.app        import ConnectEdApp
from ConnectEd.core.types import Edge, EdgeLoc

from ConnectEd.widgets.graphics.properties import PropertiesMixin
from ConnectEd.widgets.graphics.query      import QueryWindow

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.ellipse   import EllipseItem
from ConnectEd.widgets.graphics.items.gate      import AndGateItem
from ConnectEd.widgets.graphics.items.line      import LineItem
from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.polyline  import PolylineItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.items.segment   import SegmentItem
from ConnectEd.widgets.graphics.items.tap       import TapItem
from ConnectEd.widgets.graphics.items.text      import TextItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene
from ConnectEd.widgets.graphics.views.diagram   import DiagramView

from ConnectEd.widgets.graphics.views.diagram.state import base


@pytest.fixture
def view(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    monkeypatch    : pytest.MonkeyPatch
) -> Iterator[DiagramView]:
    status = SimpleNamespace(setText=lambda _text: None)
    window = SimpleNamespace(
        statusBar=lambda: SimpleNamespace(status=status, xy=status, zoom=status)
    )
    monkeypatch.setattr(base, "window", lambda: window)
    scene = DiagramScene(fresh=False)
    view  = DiagramView(scene)
    yield view
    for query in getattr(view, "_query_windows", []):
        query.close()
    view.setScene(None)
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()
    assert qt_exceptions == []


def _query(view : DiagramView, *items : QGraphicsItem) -> QueryWindow:
    """Select items and choose Edit > Query."""
    scene = view.scene()
    assert isinstance(scene, DiagramScene)
    scene.clearSelection()
    for item in items:
        item.setSelected(True)
    view.editQuery()
    window = view._query_windows[-1]
    assert window.isVisible()
    return window


def _rows(window : QueryWindow) -> list[QStandardItem]:
    """The rows of the items at the top level."""
    root = window._model.invisibleRootItem()
    assert root is not None
    return [_child(root, r) for r in range(root.rowCount())]


def _child(row : QStandardItem, r : int, c : int = 0) -> QStandardItem:
    child = row.child(r, c)
    assert child is not None
    return child


def _values(row : QStandardItem) -> dict[str, str]:
    """An item's properties, as shown."""
    return {
        _child(row, r, 1).text(): _child(row, r, 2).text()
        for r in range(row.rowCount())
        if row.child(r, 1) is not None
    }


_ITEMS : dict[str, Callable[[], QGraphicsItem]] = {
    "block"     : lambda: BlockItem(QPointF(0, 0), QPointF(100, 100)),
    "gate"      : lambda: AndGateItem(2),
    "port"      : PortItem,
    "tap"       : TapItem,
    "label"     : lambda: NetLabelItem(name="Name", value="data"),
    "text"      : TextItem,
    "line"      : lambda: LineItem(QPointF(0, 0), QPointF(50, 50)),
    "rectangle" : lambda: RectangleItem(QPointF(0, 0), QPointF(60, 60)),
    "ellipse"   : lambda: EllipseItem(QPointF(0, 0), QPointF(60, 60)),
    "polyline"  : lambda: PolylineItem(
        QPointF(0, 0), [QPointF(50, 0), QPointF(50, 50)]
    ),
}


@pytest.mark.parametrize("make", _ITEMS.values(), ids=_ITEMS.keys())
def test_lists_every_property(
    view : DiagramView, make : Callable[[], QGraphicsItem]
) -> None:
    item = make()
    assert isinstance(item, PropertiesMixin)
    view.scene().addItems([item])
    row, = _rows(_query(view, item))
    assert row.text() == type(item).__name__
    assert _values(row).keys() == item.properties.keys()


def test_shows_the_values(view : DiagramView) -> None:
    rect = RectangleItem(QPointF(0, 0), QPointF(60, 40))
    view.scene().addItems([rect])
    rect.properties["Line Color"].setValue(QColor("#123456"))
    rect.properties["Line Style"].setValue(Qt.PenStyle.DashLine)
    row, = _rows(_query(view, rect))
    values = _values(row)
    assert values["Width"]      == "60"
    assert values["MirrorH"]    == "False"
    assert values["Origin"]     == rect.properties["Origin"].value().value
    assert values["Line Color"] == "#123456"
    assert values["Line Style"] == "DashLine"
    assert values["Fill Color"] == ""  # not set


def test_lists_a_pin_under_its_block(view : DiagramView) -> None:
    block = BlockItem(QPointF(0, 0), QPointF(100, 100))
    view.scene().addItems([block])
    pin = view.scene().addBlockPin(block, BlockPinItem())
    pin.setLoc(EdgeLoc(Edge.LEFT, 50.0))
    row, = _rows(_query(view, block))
    pins = [
        _child(row, r) for r in range(row.rowCount())
        if _child(row, r).text() == "BlockPinItem"
    ]
    assert len(pins) == 1
    assert _values(pins[0]).keys() == pin.properties.keys()


def test_lists_each_selected_item(view : DiagramView) -> None:
    rect = RectangleItem(QPointF(0, 0), QPointF(60, 40))
    line = LineItem(QPointF(100, 0), QPointF(150, 50))
    view.scene().addItems([rect, line])
    names = {row.text() for row in _rows(_query(view, rect, line))}
    assert names == {"RectangleItem", "LineItem"}


def test_a_wire(view : DiagramView) -> None:
    scene = view.scene()
    scene.addSegment(QPointF(0, 0), QPointF(100, 0), undoable=True)
    wire, = [item for item in scene.items() if isinstance(item, SegmentItem)]
    row, = _rows(_query(view, wire))
    assert row.text() == "SegmentItem"


def test_forgets_closed_windows(view : DiagramView) -> None:
    rect = RectangleItem(QPointF(0, 0), QPointF(60, 40))
    view.scene().addItems([rect])
    first  = _query(view, rect)
    second = _query(view, rect)
    assert view._query_windows == [first, second]
    first.close()
    third = _query(view, rect)
    assert view._query_windows == [second, third]


def test_values_cannot_be_typed_over(view : DiagramView) -> None:
    rect = RectangleItem(QPointF(0, 0), QPointF(60, 40))
    view.scene().addItems([rect])
    window = _query(view, rect)
    assert window._view.editTriggers() == \
        QAbstractItemView.EditTrigger.NoEditTriggers
