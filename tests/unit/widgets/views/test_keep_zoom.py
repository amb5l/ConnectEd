"""A view keeps its zoom and position when shown again (review December #57)."""

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from types           import SimpleNamespace
from collections.abc import Iterator

from PyQt6.QtCore    import QPoint, QPointF
from PyQt6.QtWidgets import QApplication

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene
from ConnectEd.widgets.graphics.views.diagram  import DiagramView, mouse, private

from ConnectEd.widgets.graphics.views.diagram.state import base


@pytest.fixture
def view(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    monkeypatch    : pytest.MonkeyPatch
) -> Iterator[DiagramView]:
    label  = SimpleNamespace(setText=lambda _text: None)
    window = SimpleNamespace(
        statusBar=lambda: SimpleNamespace(status=label, xy=label, zoom=label)
    )
    for module in (base, mouse, private):
        monkeypatch.setattr(module, "window", lambda: window)
    scene = DiagramScene(fresh=False)
    view  = DiagramView(scene)
    view.resize(800, 600)
    view.show()
    QApplication.processEvents()
    yield view
    view.hide()
    view.setScene(None)
    assert qt_exceptions == []


def _place(view : DiagramView) -> tuple[float, QPointF]:
    return view._zoom, view.mapToScene(QPoint(0, 0))


def test_a_new_view_shows_the_whole_sheet(view : DiagramView) -> None:
    opened = _place(view)
    view.viewZoomSheet()
    assert opened == _place(view)
    viewport = view.viewport()
    assert viewport is not None
    seen = view.mapToScene(viewport.rect()).boundingRect()
    scene = view.scene()
    assert scene is not None
    assert seen.contains(scene._sheet_rect)


def test_showing_a_view_again_keeps_its_place(view : DiagramView) -> None:
    view._zoomAbs(2.0)
    view.centerOn(400, 300)
    kept = _place(view)
    view.hide()
    view.show()
    QApplication.processEvents()
    assert _place(view) == kept


def test_the_first_resize_keeps_the_zoom(view : DiagramView) -> None:
    view._zoomAbs(2.0)
    view.centerOn(400, 300)
    kept = _place(view)
    view.resize(900, 700)
    QApplication.processEvents()
    assert _place(view) == kept
