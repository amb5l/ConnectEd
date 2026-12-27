"""Marquees, panning, and choosing between items at a point
(review December #60)."""

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from types           import SimpleNamespace
from collections.abc import Callable, Iterator

from PyQt6.QtCore    import Qt, QEvent, QPoint, QPointF
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui     import QAction, QMouseEvent

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.menu import Menu

from ConnectEd.widgets.graphics.items.polyline  import PolylineItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene
from ConnectEd.widgets.graphics.views.diagram   import DiagramView, mouse, private

from ConnectEd.widgets.graphics.views.diagram.state import base

NONE   = Qt.KeyboardModifier.NoModifier
SHIFT  = Qt.KeyboardModifier.ShiftModifier
CTRL   = Qt.KeyboardModifier.ControlModifier
ALT    = Qt.KeyboardModifier.AltModifier
LEFT   = Qt.MouseButton.LeftButton
MIDDLE = Qt.MouseButton.MiddleButton


class _Diagram:
    """Two rectangles apart, r1 and r2, and a third, r3, partly over r2."""

    def __init__(self) -> None:
        self.scene = DiagramScene(fresh=False)
        self.r1, self.r2, self.r3 = self.rects = [
            RectangleItem(QPointF(x, 100), QPointF(x + 100, 200))
            for x in (100, 300, 340)
        ]
        self.scene.addItems(self.rects)
        self.scene.clearSelection()
        self.view = DiagramView(self.scene)
        self.view.resize(800, 600)
        self.view.show()
        QApplication.processEvents()
        self.view.resetTransform()
        self.view.centerOn(300, 200)

    def send(
        self,
        kind      : QEvent.Type,
        spos      : QPointF,
        button    : Qt.MouseButton,
        modifiers : Qt.KeyboardModifier = NONE
    ) -> None:
        """A mouse event at a point, as the viewport passes it to the view."""
        vpos = self.view.mapFromScene(spos).toPointF()
        up   = kind == QEvent.Type.MouseButtonRelease
        event = QMouseEvent(
            kind, vpos, vpos, button,
            Qt.MouseButton.NoButton if up else button, modifiers
        )
        {
            QEvent.Type.MouseButtonPress   : self.view.mousePressEvent,
            QEvent.Type.MouseMove          : self.view.mouseMoveEvent,
            QEvent.Type.MouseButtonRelease : self.view.mouseReleaseEvent,
        }[kind](event)

    def drag(
        self,
        a         : QPointF,
        b         : QPointF,
        modifiers : Qt.KeyboardModifier = NONE,
        button    : Qt.MouseButton      = LEFT,
        release   : bool                = True
    ) -> None:
        self.send(QEvent.Type.MouseButtonPress, a, button, modifiers)
        self.send(QEvent.Type.MouseMove, a + (b - a) / 2, button, modifiers)
        self.send(QEvent.Type.MouseMove, b, button, modifiers)
        if release:
            self.send(QEvent.Type.MouseButtonRelease, b, button, modifiers)

    def click(self, a : QPointF, modifiers : Qt.KeyboardModifier = NONE) -> None:
        self.send(QEvent.Type.MouseButtonPress,   a, LEFT, modifiers)
        self.send(QEvent.Type.MouseButtonRelease, a, LEFT, modifiers)

    def selected(self) -> list[int]:
        """Which rectangles are selected: 1, 2 and 3."""
        return [i for i, r in enumerate(self.rects, 1) if r.isSelected()]

    def select(self, *rects : RectangleItem) -> None:
        self.scene.clearSelection()
        for rect in rects:
            rect.setSelected(True)


@pytest.fixture
def d(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    monkeypatch    : pytest.MonkeyPatch
) -> Iterator[_Diagram]:
    status = SimpleNamespace(setText=lambda _text: None)
    window = SimpleNamespace(
        statusBar=lambda: SimpleNamespace(status=status, xy=status, zoom=status)
    )
    for module in (base, mouse, private):
        monkeypatch.setattr(module, "window", lambda: window)
    diagram = _Diagram()
    yield diagram
    diagram.scene.endInteractions()
    diagram.view.hide()
    diagram.view.setScene(None)
    # Freeing a scene whose undo stack holds commands aborts the process.
    diagram.scene.undo_stack.clear()
    assert qt_exceptions == []


EMPTY  = QPointF( 60,  60)  # clear of every rectangle
ON_R1  = QPointF(125, 125)
ON_R23 = QPointF(365, 125)  # on r3, which is on top of r2


# --- cancelling ---------------------------------------------------------------

def _idle(d : _Diagram) -> bool:
    return d.view.state is d.view.stateIdle


@pytest.mark.parametrize("button, modifiers", [
    (LEFT, NONE), (LEFT, SHIFT), (MIDDLE, CTRL)
], ids=["select", "add", "zoom"])
def test_cancel_removes_the_marquee(
    d : _Diagram, button : Qt.MouseButton, modifiers : Qt.KeyboardModifier
) -> None:
    band = d.view.marquee.rubber_band
    zoom = d.view._zoom
    d.drag(EMPTY, QPointF(220, 220), modifiers, button, release=False)
    assert band.isVisible()
    d.view.editCancel()
    assert not band.isVisible()
    # the button is still down: moving and letting go do nothing
    d.send(QEvent.Type.MouseMove, QPointF(250, 250), button, modifiers)
    d.send(QEvent.Type.MouseButtonRelease, QPointF(250, 250), button, modifiers)
    assert not band.isVisible()
    assert _idle(d) and d.selected() == [] and d.view._zoom == zoom


def test_another_command_removes_the_marquee(d : _Diagram) -> None:
    d.view.editSelectArea()
    d.click(EMPTY)
    assert d.view.marquee.rubber_band.isVisible()
    d.view.viewPan()
    assert not d.view.marquee.rubber_band.isVisible()


@pytest.mark.parametrize("tool", [False, True], ids=["middle drag", "Pan"])
def test_cancel_restores_the_cursor(d : _Diagram, tool : bool) -> None:
    before = d.view.cursor().shape()
    if tool:
        d.view.viewPan()
        d.click(EMPTY)
    else:
        d.drag(EMPTY, QPointF(100, 90), button=MIDDLE, release=False)
    assert d.view.cursor().shape() == Qt.CursorShape.ClosedHandCursor
    d.view.editCancel()
    assert d.view.cursor().shape() == before
    assert d.view._pan_pos is None
    d.send(QEvent.Type.MouseMove, QPointF(150, 150), MIDDLE)
    assert _idle(d)


def test_a_finished_pan_restores_the_cursor(d : _Diagram) -> None:
    before = d.view.cursor().shape()
    d.drag(EMPTY, QPointF(100, 90), button=MIDDLE)
    assert d.view.cursor().shape() == before
    assert _idle(d)


# --- selecting with a marquee -------------------------------------------------

@pytest.mark.parametrize("modifiers, result", [
    (NONE        , [1]       ),  # a new selection
    (SHIFT       , [1, 2, 3] ),  # added
    (CTRL        , [2, 3]    ),  # r1 toggled
    (CTRL | SHIFT, [1, 2, 3] ),  # added
], ids=["none", "shift", "ctrl", "ctrl+shift"])
def test_marquee_over_a_selected_item(
    d : _Diagram, modifiers : Qt.KeyboardModifier, result : list[int]
) -> None:
    d.select(*d.rects)
    d.drag(EMPTY, QPointF(220, 220), modifiers)
    assert d.selected() == result


@pytest.mark.parametrize("modifiers, result", [
    (NONE, [1]), (SHIFT, [1, 2]), (CTRL, [1, 2])
], ids=["none", "shift", "ctrl"])
def test_marquee_over_an_unselected_item(
    d : _Diagram, modifiers : Qt.KeyboardModifier, result : list[int]
) -> None:
    d.select(d.r2)
    d.drag(EMPTY, QPointF(220, 220), modifiers)
    assert d.selected() == result


def test_plain_marquee_over_nothing_clears_the_selection(d : _Diagram) -> None:
    d.select(d.r1)
    d.drag(EMPTY, QPointF(80, 80))
    assert d.selected() == []


# --- the Alt+click chooser ----------------------------------------------------

@pytest.fixture
def choose(monkeypatch : pytest.MonkeyPatch) -> Callable[..., list[Menu]]:
    """Answer the chooser: hover over some entries, then pick one or none."""
    def setup(hover : list[int], pick : int | None) -> list[Menu]:
        shown : list[Menu] = []
        def exec_(menu : Menu, *_ : object) -> QAction | None:
            shown.append(menu)
            for i in hover:
                menu.hovered.emit(menu.actions()[i])
            if pick is None:
                return None
            action = menu.actions()[pick]
            action.trigger()  # as Qt does
            return action
        monkeypatch.setattr(Menu, "exec", exec_)
        return shown
    return setup


def test_chooser_lists_the_items(d : _Diagram, choose : Callable) -> None:
    shown = choose([], None)
    d.click(ON_R23, ALT)
    assert len(shown) == 1
    d.click(ON_R1, ALT)  # only one item there, so there is no choice
    assert len(shown) == 1
    assert d.selected() == [1]


# entries: 0 is r3, on top, and 1 is r2
@pytest.mark.parametrize("hover", [[], [1], [0, 1], [1, 0, 1]])
@pytest.mark.parametrize("modifiers, before, after", [
    (ALT         , []    , [2]    ),
    (ALT         , [1]   , [2]    ),
    (ALT         , [2, 3], [2]    ),
    (ALT | SHIFT , [1]   , [1, 2] ),
    (ALT | CTRL  , [1]   , [1, 2] ),
    (ALT | CTRL  , [1, 2], [1]    ),
])
def test_choosing(
    d         : _Diagram,
    choose    : Callable,
    hover     : list[int],
    modifiers : Qt.KeyboardModifier,
    before    : list[int],
    after     : list[int]
) -> None:
    choose(hover, 1)
    d.select(*(d.rects[i - 1] for i in before))
    d.click(ON_R23, modifiers)
    assert d.selected() == after


@pytest.mark.parametrize("modifiers", [ALT, ALT | SHIFT, ALT | CTRL])
@pytest.mark.parametrize("before", [[], [1], [2], [1, 3]])
def test_dismissing_the_chooser_changes_nothing(
    d         : _Diagram,
    choose    : Callable,
    modifiers : Qt.KeyboardModifier,
    before    : list[int]
) -> None:
    choose([0, 1, 0], None)
    d.select(*(d.rects[i - 1] for i in before))
    d.click(ON_R23, modifiers)
    assert d.selected() == before


def test_dismissing_the_chooser_keeps_the_editing_mode(
    d : _Diagram, choose : Callable
) -> None:
    line = PolylineItem(QPointF(320, 125), [QPointF(420, 125), QPointF(420, 300)])
    d.scene.addItems([line])
    d.scene.clearSelection()
    line.setSelected(True)
    line.setSelectMode(1)
    shown = choose([0, 1, 0, 1], None)
    d.click(ON_R23, ALT)
    assert shown != []
    assert line.isSelected() and line.selectMode() == 1


# --- Zoom Area ----------------------------------------------------------------

@pytest.mark.parametrize("dx, dy", [(0, 0), (90, 0), (0, 90), (-90, 0), (0, -90)])
def test_zoom_area_with_no_area_does_nothing(
    d : _Diagram, dx : int, dy : int
) -> None:
    zoom   = d.view._zoom
    centre = d.view.mapToScene(QPoint(400, 300))
    d.view.viewZoomArea()
    d.click(QPointF(200, 200))
    d.click(QPointF(200 + dx, 200 + dy))
    assert d.view._zoom == zoom
    assert d.view.mapToScene(QPoint(400, 300)) == centre
    assert _idle(d) and not d.view.marquee.rubber_band.isVisible()


def test_zoom_area_zooms(d : _Diagram) -> None:
    d.view.viewZoomArea()
    d.click(QPointF(100, 100))
    d.click(QPointF(200, 180))
    assert d.view.transform().m11() > 2
    centre = d.view.mapToScene(d.view.viewport().rect().center())
    assert (centre - QPointF(150, 140)).manhattanLength() < 5
