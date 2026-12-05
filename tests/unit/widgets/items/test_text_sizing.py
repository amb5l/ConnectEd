"""Text sizes with padding, and resizing from a grip (review §3 #12, #18)."""

from __future__ import annotations

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QPointF, QSizeF

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.base_text import BaseTextItem, TextResizeGripItem
from ConnectEd.widgets.graphics.items.grip      import GripItem
from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.text      import TextItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene

PAD = 5.0


@pytest.fixture
def scene(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[DiagramScene]:
    scene = DiagramScene(fresh=False)
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()
    assert qt_exceptions == []


def _padded(scene : DiagramScene, item : BaseTextItem) -> BaseTextItem:
    scene.addItem(item)
    item.setPos(100, 100)
    for side in ("Left", "Right", "Top", "Bottom"):
        item.properties[f"Pad {side}"].setValue(PAD)
    return item


@pytest.fixture
def text(scene : DiagramScene) -> BaseTextItem:
    """An automatically sized text item with padding on every side."""
    item = TextItem()
    item.setText("hello world")
    _padded(scene, item)
    assert (item.width(), item.height()) == (-1.0, -1.0)
    return item


def _grip(item : BaseTextItem, handle : str) -> GripItem:
    scene = item.scene()
    assert scene is not None
    item.setSelected(True)
    return next(
        grip for grip in scene.items()
        if isinstance(grip, GripItem) and grip.item() is item
        and (h := grip.handle()) is not None and h.id().value == handle
    )


def _state(item : BaseTextItem) -> tuple[QPointF, float, float, QSizeF]:
    return (item.pos(), item.width(), item.height(), item.boundingRect().size())


def test_content_size_is_the_drawn_size_less_padding(text : BaseTextItem) -> None:
    drawn = text.boundingRect().size()
    assert text.contentWidth()  == drawn.width()  - 2 * PAD
    assert text.contentHeight() == drawn.height() - 2 * PAD


@pytest.mark.parametrize("name", ["Width", "Height"])
def test_auto_size_off_does_not_move_the_box(
    scene : DiagramScene,
    text  : BaseTextItem,
    name  : str,
) -> None:
    """#12: the padded size was stored as the unpadded one, so the box grew."""
    drawn  = text.boundingRect().size()
    before = _state(text)
    prop   = text.properties[name]
    size   = text.contentWidth() if name == "Width" else text.contentHeight()

    text._toggleAutoSize(name, size)
    assert prop.value() == size >= 0.0, "fixed, at the size it was drawn"
    assert text.boundingRect().size() == drawn, "the box does not jump"

    scene.undo()
    assert _state(text) == before, "#12: Auto Width/Height is one undo step"
    scene.redo()
    assert prop.value() == size

    text._toggleAutoSize(name, size)
    assert prop.value() == -1.0, "and back to automatic"
    assert text.boundingRect().size() == drawn


def test_a_net_label_keeps_its_box_too(scene : DiagramScene) -> None:
    label = NetLabelItem()
    label.setName("data")
    _padded(scene, label)
    drawn = label.boundingRect().size()
    assert label.width() < 0.0
    label._toggleAutoSize("Width", label.contentWidth())
    assert label.width() == drawn.width() - 2 * PAD
    assert label.boundingRect().size() == drawn
    scene.undo()
    assert label.width() < 0.0 and label.boundingRect().size() == drawn


def test_a_text_item_has_its_own_resize_grips(text : BaseTextItem) -> None:
    assert type(_grip(text, "Bottom Right")) is TextResizeGripItem
    assert type(_grip(text, "Middle Center")) is not TextResizeGripItem


def test_resizing_from_a_grip_grows_the_box_by_the_drag(
    scene : DiagramScene,
    text  : BaseTextItem,
) -> None:
    """#12: with padding, the box grew by the drag and by the padding."""
    drawn = text.boundingRect().size()
    scene.editMoveGrip(_grip(text, "Bottom Right"), QPointF(20, 20), undoable=True)
    assert text.boundingRect().size() == drawn + QSizeF(20, 20)
    assert text.width()  == drawn.width()  - 2 * PAD + 20
    assert text.height() == drawn.height() - 2 * PAD + 20


@pytest.mark.parametrize(("handle", "drag"), [
    ("Bottom Right", QPointF(20, 20)),
    ("Top Left",     QPointF(20, 20)),      # shrinks, and clamps the height at 0
    ("Top Left",     QPointF(-20, -20)),
    ("Middle Right", QPointF(20, 0)),
])
def test_undo_of_a_grip_resize_restores_the_automatic_size(
    scene  : DiagramScene,
    text   : BaseTextItem,
    handle : str,
    drag   : QPointF,
) -> None:
    """#18: undo left a fixed size, and not always the one it had."""
    before = _state(text)
    scene.editMoveGrip(_grip(text, handle), drag, undoable=True)
    after = _state(text)
    assert after != before
    scene.undo()
    assert _state(text) == before
    scene.redo()
    assert _state(text) == after
    scene.undo()
    assert _state(text) == before


def test_undo_of_a_grip_resize_restores_a_fixed_size(
    scene : DiagramScene,
    text  : BaseTextItem,
) -> None:
    text.setWidth(80.0)
    text.setHeight(30.0)
    before = _state(text)
    scene.editMoveGrip(_grip(text, "Top Left"), QPointF(200, 200), undoable=True)
    assert (text.width(), text.height()) == (0.0, 0.0), "clamped"
    scene.undo()
    assert _state(text) == before
