"""Unit tests for DiagramScene.bitmap()."""

from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QSizeF
from PyQt6.QtGui  import QImage

from ConnectEd.app                              import ConnectEdApp
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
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
