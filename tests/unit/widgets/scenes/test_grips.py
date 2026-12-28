"""The grips on show follow the selection, without going through all of it at
each change (review December #70)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import random
import pytest

from collections.abc import Iterator

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QApplication

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.grip      import GripItem
from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.polyline  import PolylineItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene

from ConnectEd.widgets.graphics.items.mixin.handle import ItemHandlesMixin


@pytest.fixture
def scene(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[DiagramScene]:
    QApplication.processEvents()  # let scenes of earlier tests report first
    scene = DiagramScene(fresh=False)
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()
    assert qt_exceptions == []


def _fill(scene : DiagramScene, count : int) -> None:
    """Labelled wires, and one of each of several other items."""
    for i in range(count):
        y = i * 100.0
        scene.addSegment(QPointF(0, y), QPointF(100, y), undoable=True)
        label = NetLabelItem(name="Name", value=f"n{i}", pos=QPointF(50, y))
        scene.addItems([label], undoable=True)
    others = [BlockItem(), PortItem(), RectangleItem(), PolylineItem(
        QPointF(0, 0), vertices=[QPointF(100, 0), QPointF(100, 100)]
    )]
    for i, item in enumerate(others):
        item.setPos(1000.0 + i * 500, 0)
        scene.addItems([item], undoable=True)
    scene.clearSelection()


def _shown(scene : DiagramScene) -> set[GripItem]:
    return {
        item for item in scene.items()
        if isinstance(item, GripItem) and item.isVisible()
    }


def _assertGripsRight(scene : DiagramScene) -> int:
    """Hiding and showing them all again changes nothing."""
    shown = _shown(scene)
    scene.updateGrips()
    assert _shown(scene) == shown
    return len(shown)


@pytest.mark.parametrize("seed", range(4))
def test_grips_follow_the_selection(scene : DiagramScene, seed : int) -> None:
    _fill(scene, 6)
    rng   = random.Random(seed)
    most  = 0
    index = scene.undo_stack.index()
    for _ in range(80):
        items = [
            item for item in scene.items()
            if isinstance(item, ItemHandlesMixin) and item.parentItem() is None
        ]
        kind = rng.choice((
            "select", "select", "select", "deselect", "all", "none", "mode",
            "delete", "undo", "undo", "redo", "hide",
        ))
        if kind in ("select", "deselect") and items:
            rng.choice(items).setSelected(kind == "select")
        elif kind == "all":
            scene.editSelectAll()
        elif kind == "none":
            scene.clearSelection()
        elif kind == "mode":
            for item in scene.selectedItems():
                if isinstance(item, PolylineItem):
                    item.cycleSelectMode()
        elif kind == "delete" and scene.selectedItems():
            scene.editDelete(undoable=True)
        elif kind == "undo" and scene.undo_stack.index() > index:
            scene.undo()
        elif kind == "redo":
            scene.redo()
        elif kind == "hide":  # as when the scene is drawn as an image
            scene.hideGrips()
            assert _shown(scene) == set()
            scene.updateGripsForSelection()
        most = max(most, _assertGripsRight(scene))
    assert most > 20, "the test must cover several items with grips"
    scene.clearSelection()
    assert _shown(scene) == set()


def test_deleting_many_items_updates_the_grips_of_each_only_a_few_times(
    scene : DiagramScene, monkeypatch : pytest.MonkeyPatch
) -> None:
    """Work rather than time, which depends on how busy the computer is."""
    count = 30
    _fill(scene, count)
    scene.editSelectAll()
    calls = 0
    real  = ItemHandlesMixin.setGripsVisible

    def counted(self : ItemHandlesMixin, visible : bool) -> None:
        nonlocal calls
        calls += 1
        real(self, visible)

    monkeypatch.setattr(ItemHandlesMixin, "setGripsVisible", counted)
    scene.editDelete(undoable=True)
    assert 0 < calls <= 10 * count
    calls = 0
    scene.undo()
    assert calls <= 10 * count
