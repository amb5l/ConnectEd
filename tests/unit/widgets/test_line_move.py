"""Moving a line notifies its endpoint properties (review §3 #17)."""

import pytest

from collections.abc import Iterator

from PyQt6.QtCore import QPointF

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.line     import LineItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene


@pytest.fixture
def scene(connect_ed_app : ConnectEdApp) -> Iterator[DiagramScene]:
    scene = DiagramScene(fresh=False)
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()


def test_line_moves_without_error(
    scene         : DiagramScene,
    qt_exceptions : list[BaseException],
) -> None:
    line = LineItem(QPointF(0, 0), QPointF(100, 50))
    scene.addItems([line], undoable=True)
    line.setPos(QPointF(10, 20))
    line.moveBy(5, 5)
    line.setP1(QPointF(0, 0))
    assert qt_exceptions == []
    assert (line.p1(), line.p2()) == (QPointF(0, 0), QPointF(115, 75))


def test_line_move_notifies_endpoints(
    scene         : DiagramScene,
    qt_exceptions : list[BaseException],
) -> None:
    line = LineItem(QPointF(0, 0), QPointF(100, 50))
    scene.addItems([line], undoable=True)
    notified : list[str] = []
    for name in ("X1", "Y1", "X2", "Y2"):
        line.properties[name].subscribe(lambda name=name: notified.append(name))
    line.moveBy(5, 5)
    assert qt_exceptions == []
    assert set(notified) == {"X1", "Y1", "X2", "Y2"}
