"""Unit tests for DiagramScene.bitmap()."""

import pytest

from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QRect, QSizeF
from PyQt6.QtGui  import QImage

from ConnectEd.app                              import ConnectEdApp
from ConnectEd.widgets.graphics.items.base_text import TextLineRenderer
from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.items.text      import TextItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene


def test_bitmap_matches_sheet_size(connect_ed_app : ConnectEdApp) -> None:
    scene = DiagramScene(fresh=False)
    image = scene.bitmap()

    assert isinstance(image, QImage)
    assert image.width()  == int(scene._sheet_rect.width())
    assert image.height() == int(scene._sheet_rect.height())


def test_bitmap_encodes_as_png(connect_ed_app : ConnectEdApp) -> None:
    scene = DiagramScene(fresh=False)
    image = scene.bitmap()

    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, b"PNG")
    assert len(buffer.data()) > 0


def test_bitmap_includes_items_outside_sheet(connect_ed_app : ConnectEdApp) -> None:
    scene = DiagramScene(fresh=False)
    sheet = scene._sheet_rect
    rect  = RectangleItem(
        QPointF(sheet.right() + 100.0, sheet.bottom() + 100.0),
        QSizeF(40.0, 50.0),
    )
    scene.addItem(rect)

    image  = scene.bitmap()
    source = scene.allRect()

    assert source.contains(sheet)
    assert source.width()  > sheet.width()
    assert source.height() > sheet.height()
    assert image.width()  == int(source.width())
    assert image.height() == int(source.height())


@pytest.mark.parametrize("width", (-1.0, 20.0), ids=("whole", "clipped"))
@pytest.mark.parametrize("block", (False, True), ids=("line", "block"))
def test_bitmap_includes_selected_text(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    block          : bool,
    width          : float,
) -> None:
    """Painting it raised an error, as there is no widget to paint on
    (review December #74)."""
    scene = DiagramScene(fresh=False)
    text  = TextItem(
        text="MMMMMMMM", pos=QPointF(300, 300), block=block, width=width
    )
    scene.addItem(text)
    corner = scene.allRect().topLeft()
    area   = QRect(290, 290, 200, 40).translated(-corner.toPoint())
    text.setVisible(False)
    empty = scene.bitmap().copy(area)
    text.setVisible(True)
    text.setSelected(True)
    if not block:
        line = next(i for i in text.childItems() if isinstance(i, TextLineRenderer))
        assert (line._clip_rect is not None) == (width > 0), "both ways of painting"
    image = scene.bitmap().copy(area)
    assert qt_exceptions == []
    assert image != empty, "the text is in the picture"
    assert text.isSelected()


def test_bitmap_with_everything_selected(
    connect_ed_app : ConnectEdApp, qt_exceptions : list[BaseException]
) -> None:
    scene = DiagramScene(fresh=False)
    items = [
        BlockItem(), PortItem(), RectangleItem(), TextItem(text="note"),
        NetLabelItem(name="Name", value="data"),
    ]
    for i, item in enumerate(items):
        item.setPos(200.0 + 150 * i, 300.0)
        scene.addItem(item)
    scene.addSegment(QPointF(100, 500), QPointF(300, 500))
    for item in scene.items():  # an item's labels too, which Select All leaves
        item.setSelected(True)
    scene.bitmap()
    assert qt_exceptions == []
