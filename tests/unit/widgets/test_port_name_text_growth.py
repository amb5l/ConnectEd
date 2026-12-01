"""Port name property text must grow away from the cleat when rotated 180°."""

import pytest

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QGraphicsSimpleTextItem

from ConnectEd.app        import ConnectEdApp
from ConnectEd.core.types import RectHandleId

from ConnectEd.widgets.graphics.properties     import PropertiesMixin
from ConnectEd.widgets.graphics.items.label    import LabelItem
from ConnectEd.widgets.graphics.items.port     import PortItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene


def _nameLabel(owner : PropertiesMixin) -> LabelItem | None:
    labels = owner.labelItems(owner.properties["Name"])
    return labels[0] if labels else None


def _glyph_scene_rect(label : LabelItem) -> tuple[float, float, float, float]:
    rect = label._child.mapToScene(
        QGraphicsSimpleTextItem.boundingRect(label._child)
    ).boundingRect()
    return rect.left(), rect.right(), rect.top(), rect.bottom()


def _child_scene_rect(port : PortItem) -> tuple[float, float]:
    label = _nameLabel(port)
    assert label is not None
    left, right, _top, _bottom = _glyph_scene_rect(label)
    return left, right


def test_input_port_name_grows_away_from_cleat(
    connect_ed_app : ConnectEdApp,
) -> None:
    scene = DiagramScene(fresh=False)
    port = PortItem()
    port.setRotation(180)
    port.setPos(QPointF(100, 100))
    port.setName("A")
    scene.addItem(port)

    label = _nameLabel(port)
    assert label is not None
    origin_x = label.mapToScene(label.getOriginHandle().pos()).x()
    right_h_x = label.mapToScene(
        label.getHandle(RectHandleId.MIDDLE_RIGHT).pos()
    ).x()
    child_l, child_r = _child_scene_rect(port)

    port.setName("ABCDEFGH")

    origin_x2 = label.mapToScene(label.getOriginHandle().pos()).x()
    right_h_x2 = label.mapToScene(
        label.getHandle(RectHandleId.MIDDLE_RIGHT).pos()
    ).x()
    child_l2, child_r2 = _child_scene_rect(port)

    assert origin_x2 == pytest.approx(origin_x)
    assert child_r2 == pytest.approx(origin_x2, abs=0.5)
    assert right_h_x2 == pytest.approx(child_l2, abs=0.5)
    assert right_h_x2 < right_h_x


def test_output_port_name_grows_away_from_cleat(
    connect_ed_app : ConnectEdApp,
) -> None:
    scene = DiagramScene(fresh=False)
    port = PortItem()
    port.setRotation(0)
    port.setPos(QPointF(100, 100))
    port.setName("A")
    scene.addItem(port)

    label = _nameLabel(port)
    assert label is not None
    origin_x = label.mapToScene(label.getOriginHandle().pos()).x()
    right_h_x = label.mapToScene(
        label.getHandle(RectHandleId.MIDDLE_RIGHT).pos()
    ).x()
    child_l, child_r = _child_scene_rect(port)

    port.setName("ABCDEFGH")

    origin_x2 = label.mapToScene(label.getOriginHandle().pos()).x()
    right_h_x2 = label.mapToScene(
        label.getHandle(RectHandleId.MIDDLE_RIGHT).pos()
    ).x()
    child_l2, child_r2 = _child_scene_rect(port)

    assert origin_x2 == pytest.approx(origin_x)
    assert child_l2 == pytest.approx(origin_x2, abs=0.5)
    assert right_h_x2 == pytest.approx(child_r2, abs=0.5)
    assert right_h_x2 > right_h_x


def test_port_name_origin_change_keeps_scene_position(
    connect_ed_app : ConnectEdApp,
) -> None:
    scene = DiagramScene(fresh=False)
    port = PortItem()
    port.setRotation(180)
    port.setName("X[7:0]")
    port.setPos(QPointF(70, 220))
    scene.addItem(port)

    label = _nameLabel(port)
    assert label is not None
    before_l, before_r, before_t, before_b = _glyph_scene_rect(label)
    handle_before = label.mapToScene(label.handleRect()).boundingRect()

    label.setOrigin(RectHandleId.MIDDLE_RIGHT)
    after_l, after_r, after_t, after_b = _glyph_scene_rect(label)
    handle_after = label.mapToScene(label.handleRect()).boundingRect()

    assert after_l == pytest.approx(before_l,  abs=0.5)
    assert after_r == pytest.approx(before_r, abs=0.5)
    assert after_t == pytest.approx(before_t,   abs=0.5)
    assert after_b == pytest.approx(before_b, abs=0.5)
    assert handle_after.left()   == pytest.approx(handle_before.left(),   abs=0.5)
    assert handle_after.right()  == pytest.approx(handle_before.right(),  abs=0.5)
    assert handle_after.top()    == pytest.approx(handle_before.top(),    abs=0.5)
    assert handle_after.bottom() == pytest.approx(handle_before.bottom(), abs=0.5)
