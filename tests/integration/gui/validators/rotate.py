"""Rotate CW/CCW on several items turns them as a group: about their centre
from the Edit menu (the ] and [ keys), and about the point the context menu
was opened at. The pivot is snapped to the grid if snap is on. Wires in the
selection turn with it."""

from __future__ import annotations

from PyQt6.QtCore    import QPointF, QSizeF
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui     import QAction

from ConnectEd.scripting import Window

from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene
from ConnectEd.widgets.graphics.views.diagram   import DiagramView

from .context_menu import _contextMenuAction, _newDiagramView, _onBody

State = list[tuple[float, float, float]]


def _action(window : Window, name : str) -> QAction:
    action = getattr(window.menuBar()._actions, name)
    assert isinstance(action, QAction)
    return action


def _state(items : list[RectangleItem]) -> State:
    return [(item.pos().x(), item.pos().y(), item.rotation()) for item in items]


def _expected(before : State, pivot : QPointF, clockwise : bool) -> State:
    """A quarter turn on screen, where y runs downwards."""
    after : State = []
    for x, y, rotation in before:
        dx, dy = x - pivot.x(), y - pivot.y()
        if clockwise:
            after.append((pivot.x() - dy, pivot.y() + dx, (rotation + 90) % 360))
        else:
            after.append((pivot.x() + dy, pivot.y() - dx, (rotation - 90) % 360))
    return after


def _pivot(view : DiagramView, items : list[RectangleItem]) -> QPointF:
    return view._snap(view._itemsCenter(items))


def validateGroupRotate(window : Window) -> None:
    """Leaves a modified diagram open (validateUnsavedClose discards it)."""
    doc, view = _newDiagramView(window)
    scene = doc._object
    cw, ccw = _action(window, "editRotateCW"), _action(window, "editRotateCCW")
    pitch = view.grid.pitch
    assert view.grid.snap, "snap is on by default"

    items = [
        RectangleItem(QPointF(100, 100), QSizeF(120, 80)),
        RectangleItem(QPointF(300, 100), QSizeF(120, 80)),
        RectangleItem(QPointF(300, 300), QSizeF(60, 40)),
    ]
    scene.addItems(items, undoable=True)
    scene.clearSelection()
    a, b, c = items

    # nothing selected: nothing happens, and no empty undo step
    steps = scene.undo_stack.count()
    cw.trigger()
    assert scene.undo_stack.count() == steps

    # one item: it turns in place
    a.setSelected(True)
    before = _state(items)
    cw.trigger()
    assert _state(items) == [(before[0][0], before[0][1], 90.0), *before[1:]]
    ccw.trigger()
    assert _state(items) == before

    # two of the three: they turn about their snapped centre; the third stays
    b.setSelected(True)
    pivot = _pivot(view, [a, b])
    assert pivot.x() % pitch.x() == 0 and pivot.y() % pitch.y() == 0
    steps = scene.undo_stack.count()
    cw.trigger()
    assert _state([a, b]) == _expected(before[:2], pivot, clockwise=True)
    assert _state([c]) == before[2:], "an unselected item moved"
    for x, y, _rotation in _state([a, b]):
        assert x % pitch.x() == 0 and y % pitch.y() == 0, "an item left the grid"
    assert scene.undo_stack.count() == steps + 1
    scene.undo_stack.undo()
    assert _state(items) == before, "one undo restores positions and rotations"

    # counter-clockwise, all three
    c.setSelected(True)
    pivot = _pivot(view, items)
    ccw.trigger()
    assert _state(items) == _expected(before, pivot, clockwise=False)
    scene.undo_stack.undo()

    # four turns bring a group back to where it started
    for _ in range(4):
        cw.trigger()
    assert _state(items) == before

    # snap off: the pivot is the exact centre
    view.grid.snap = False
    home = c.pos()
    try:
        c.setPos(home + QPointF(3, 7))  # off the grid, so the centre is too
        start = _state(items)
        centre = view._itemsCenter(items)
        cw.trigger()
        for got, want in zip(_state(items), _expected(start, centre, True), strict=True):
            assert all(abs(g - w) < 1e-6 for g, w in zip(got, want, strict=True)), (
                f"{got} != {want}"
            )
        scene.undo_stack.undo()
        c.setPos(home)
    finally:
        view.grid.snap = True

    # the context menu pivots about the point it was opened at, snapped
    assert _state(items) == before, f"{_state(items)} != {before}"
    opened = _onBody(a) + QPointF(3, 4)  # off the grid, and not the centre
    pivot  = view._snap(view.mapToScene(view.mapFromScene(opened)))
    assert pivot != _pivot(view, items)
    assert pivot.x() % pitch.x() == 0 and pivot.y() % pitch.y() == 0
    _contextMenuAction(view, opened, "Rotate CW")
    assert _state(items) == _expected(before, pivot, clockwise=True)
    _contextMenuAction(view, opened, "Rotate CCW")
    assert _state(items) == before
    scene.undo_stack.undo()
    scene.undo_stack.undo()
    assert _state(items) == before

    # one item under the context menu still turns in place
    scene.clearSelection()
    _contextMenuAction(view, _onBody(a), "Rotate CW")
    assert _state(items) == [(before[0][0], before[0][1], 90.0), *before[1:]]
    scene.undo_stack.undo()

    scene.clearSelection()
    _validateWiredRotate(window, view)
    scene.clearSelection()
    QApplication.processEvents()


def _wires(scene : DiagramScene) -> set[tuple[tuple[float, float], tuple[float, float]]]:
    """Each wire as a pair of end points, in a fixed order."""
    wires = set()
    for segment in scene.netlist.segments():
        line = segment.sceneLine()
        ends = sorted([(line.x1(), line.y1()), (line.x2(), line.y2())])
        wires.add((ends[0], ends[1]))
    return wires


def _validateWiredRotate(window : Window, view : DiagramView) -> None:
    """Select All then Rotate turns the wires with everything else."""
    scene = view.scene()
    assert isinstance(scene, DiagramScene)
    ports : list[PortItem] = []
    for name, pos in (("a", QPointF(100, 500)), ("b", QPointF(300, 600))):
        port = PortItem()
        port.setName(name)
        port.setPos(pos)
        ports.append(port)
    scene.addItems(ports, undoable=True)
    scene.addSegment(ports[0].node(), QPointF(300, 500), undoable=True)
    scene.addSegment(QPointF(300, 500), ports[1].node(), undoable=True)
    scene.clearSelection()

    def joined() -> bool:
        subnet = scene.netlist.nodeSubnet(ports[0].node())
        return subnet is not None and subnet is scene.netlist.nodeSubnet(ports[1].node())

    wires = _wires(scene)
    assert len(wires) == 2 and joined()
    places = [port.pos() for port in ports]
    _action(window, "editSelectAll").trigger()
    steps = scene.undo_stack.count()
    _action(window, "editRotateCW").trigger()
    assert scene.undo_stack.count() == steps + 1, "one undo step"
    assert len(_wires(scene)) == 2 and _wires(scene) != wires, "the wires turned"
    assert [port.rotation() for port in ports] == [90.0, 90.0]
    assert joined(), "the wire still joins the ports"
    for _ in range(3):
        _action(window, "editRotateCW").trigger()
    assert _wires(scene) == wires, "four turns bring the wires back"
    assert [port.pos() for port in ports] == places and joined()
    _action(window, "editRotateCCW").trigger()
    scene.undo_stack.undo()
    assert _wires(scene) == wires and joined()
