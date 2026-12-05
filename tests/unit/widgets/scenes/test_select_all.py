"""Select All, and rotating a tap while placing it (review §3 #6)."""

from __future__ import annotations

import pytest

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

from collections.abc import Iterator

from PyQt6.QtCore import QPointF, QSizeF

from typeguard import suppress_type_checks

from ConnectEd.app import ConnectEdApp

from ConnectEd.core.types import Edge, EdgeLoc

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.items.role      import ChromeItem
from ConnectEd.widgets.graphics.items.segment   import SegmentItem
from ConnectEd.widgets.graphics.items.tap       import TapItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene

from ConnectEd.widgets.graphics.views.diagram.interaction import RotateItemMixin

from ConnectEd.widgets.graphics.views.diagram.interaction.place import \
    DiagramPlaceTapInteraction


class _FakeDiagramView:
    """Just enough of DiagramView for an interaction (see test_polyline_place)."""

    def __init__(self, scene : DiagramScene) -> None:
        self._scene = scene

    def scene(self) -> DiagramScene:
        return self._scene


@pytest.fixture
def scene(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[DiagramScene]:
    """A wired port, a rectangle and a block with a pin."""
    scene = DiagramScene(fresh=False)
    port = PortItem()
    port.setName("a")
    scene.addItem(port)
    port.setPos(0, 0)
    scene.addSegment(port.node(), QPointF(100, 0), undoable=True)
    scene.addItems(
        [RectangleItem(QPointF(0, 200), QSizeF(120, 80))], undoable=True
    )
    block = BlockItem()
    scene.addItem(block)
    block.setPos(300, 0)
    pin = BlockPinItem()
    pin.setParentItem(block)
    pin.setLoc(EdgeLoc(Edge.LEFT, 20.0))
    scene.clearSelection()
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()
    assert qt_exceptions == []


def test_select_all_selects_every_top_level_item(scene : DiagramScene) -> None:
    changes : list[None] = []
    scene.selectionChanged.connect(lambda: changes.append(None))
    scene.editSelectAll()
    selected = scene.selectedItems()
    for cls in (PortItem, SegmentItem, RectangleItem, BlockItem):
        assert any(isinstance(item, cls) for item in selected), f"no {cls.__name__}"
    expected = [
        item for item in scene.items()
        if item.parentItem() is None and not isinstance(item, ChromeItem)
        and item.isVisible()
    ]
    # Selecting an item selects its parts too, so compare the items themselves.
    assert set(scene._selectedTopItems()) == set(expected)
    pin = next(item for item in scene.items() if isinstance(item, BlockPinItem))
    assert not pin.isSelected(), "a block's pins are not selected separately"
    assert len(changes) == 1, "selectionChanged is emitted once"


def test_select_all_adds_to_a_partial_selection(scene : DiagramScene) -> None:
    port = next(item for item in scene.items() if isinstance(item, PortItem))
    port.setSelected(True)
    scene.editSelectAll()
    count = len(scene.selectedItems())
    assert count > 1 and port.isSelected()
    scene.editSelectAll()
    assert len(scene.selectedItems()) == count, "a second Select All changes nothing"


def test_select_all_on_an_empty_diagram(connect_ed_app : ConnectEdApp) -> None:
    del connect_ed_app
    scene = DiagramScene(fresh=False)
    scene.editSelectAll()
    assert scene.selectedItems() == []


def test_select_all_then_delete_empties_the_diagram(scene : DiagramScene) -> None:
    scene.editSelectAll()
    scene.editDelete(undoable=True)
    assert scene._topItems(scene.items()) == []
    assert scene.netlist.segments() == []
    scene.undo_stack.undo()
    assert sum(isinstance(item, SegmentItem) for item in scene.items()) == 1
    assert len(scene.netlist.segments()) == 1


def test_tap_rotates_while_being_placed(scene : DiagramScene) -> None:
    with suppress_type_checks():
        interaction = DiagramPlaceTapInteraction(
            _FakeDiagramView(scene), QPointF(200, 200)  # type: ignore[arg-type]
        )
    assert isinstance(interaction, RotateItemMixin), (
        "Rotate CW/CCW reach the interaction only through this mixin"
    )
    tap = interaction._item
    assert isinstance(tap, TapItem) and tap.rotation() == 0.0
    interaction.rotateCW()
    assert tap.rotation() == 90.0
    interaction.rotateCW()
    interaction.rotateCW()
    interaction.rotateCW()
    assert tap.rotation() == 0.0
    interaction.rotateCCW()
    assert tap.rotation() == 270.0
    assert tap.pos() == QPointF(200, 200), "rotating does not move the tap"
    scene.removeItem(tap)
