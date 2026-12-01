"""Polyline selection mode resets on select/deselect transitions."""

from PyQt6.QtCore import QPointF

from ConnectEd.app                             import ConnectEdApp
from ConnectEd.widgets.graphics.items.polyline import PolylineItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene


def _polyline(scene : DiagramScene) -> PolylineItem:
    item = PolylineItem(
        QPointF(0.0, 0.0),
        vertices = [QPointF(100.0, 0.0), QPointF(100.0, 100.0)],
    )
    scene.addItem(item)
    return item


def test_polyline_sel_mode_resets_on_select(
    connect_ed_app : ConnectEdApp,
) -> None:
    scene = DiagramScene(fresh=False)
    item = _polyline(scene)
    item.setSelectMode(1)

    item.setSelected(True)

    assert item.selectMode() == 0


def test_polyline_sel_mode_resets_on_deselect(
    connect_ed_app : ConnectEdApp,
) -> None:
    scene = DiagramScene(fresh=False)
    item = _polyline(scene)
    item.setSelected(True)
    item.setSelectMode(1)

    item.setSelected(False)

    assert item.selectMode() == 0


def test_polyline_loaded_starts_in_outline_mode(
    connect_ed_app : ConnectEdApp,
) -> None:
    item = PolylineItem(fresh = False)
    assert item.selectMode() == 0


def test_polyline_new_vertex_grips_visible_in_edit_mode(
    connect_ed_app : ConnectEdApp,
) -> None:
    scene = DiagramScene(fresh=False)
    item = PolylineItem(
        QPointF(0.0, 0.0),
        vertices = [QPointF(100.0, 0.0)],
    )
    scene.addItem(item)
    item.setSelected(True)
    item.setSelectMode(1)

    item.addVertex(QPointF(200.0, 0.0))

    assert item.vertex(2).isVisible()
    assert item.segment(1).isVisible()
