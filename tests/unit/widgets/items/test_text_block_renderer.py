"""Switching a text item between a line and a block (review §3 #11)."""

from __future__ import annotations

import pytest

from collections.abc import Iterator

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.base_text import TextBlockRenderer, \
                                                       TextLineRenderer, \
                                                       TextRendererMixin
from ConnectEd.widgets.graphics.items.text      import TextItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene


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


def _text(scene : DiagramScene) -> TextItem:
    item = TextItem()
    item.setText("hello")
    scene.addItem(item)
    item.setPos(100, 100)
    return item


def _renderers(scene : DiagramScene) -> list[TextRendererMixin]:
    return [item for item in scene.items() if isinstance(item, TextRendererMixin)]


def test_the_old_renderer_leaves_the_scene(scene : DiagramScene) -> None:
    item = _text(scene)
    (line,) = _renderers(scene)
    assert isinstance(line, TextLineRenderer) and not item.block()

    item.setBlock(True)
    (block,) = _renderers(scene)
    assert isinstance(block, TextBlockRenderer) and item.block()
    assert block.parentItem() is item
    assert line.scene() is None, "the old renderer is not left behind"
    assert item.text() == "hello"

    item.setBlock(False)
    (line,) = _renderers(scene)
    assert isinstance(line, TextLineRenderer)
    assert block.scene() is None
    assert item.text() == "hello"


def test_nothing_is_left_at_top_level(scene : DiagramScene) -> None:
    item = _text(scene)
    item.setBlock(True)
    item.setBlock(False)
    assert [i for i in scene.items() if i.parentItem() is None] == [item]


def test_undo_and_redo_leave_one_renderer(scene : DiagramScene) -> None:
    item = _text(scene)
    scene.editProperty(item, item.properties["Block"], value=True, undoable=True)
    assert item.block() and len(_renderers(scene)) == 1
    scene.undo()
    assert not item.block() and len(_renderers(scene)) == 1
    scene.redo()
    assert item.block() and len(_renderers(scene)) == 1


def test_a_text_item_outside_a_scene_can_switch(connect_ed_app : ConnectEdApp) -> None:
    item = TextItem()
    item.setText("hello")
    item.setBlock(True)
    assert item.block() and item.text() == "hello"
    assert len(item.childItems()) == len(TextItem().childItems())
