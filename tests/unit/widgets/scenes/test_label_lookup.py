"""Finding the net labels on a wire without a search of the whole diagram
(review December #70)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import random
import pytest

from collections.abc import Iterator
from pathlib         import Path

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QApplication

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.defs    import PITCH
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import RectHandleId

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.segment   import SegmentItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene


@pytest.fixture
def doc(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
) -> Iterator[HdlSchematicDiagramDoc]:
    QApplication.processEvents()  # let scenes of earlier tests report first
    doc = HdlSchematicDiagramDoc("top")
    yield doc
    releaseUndoStacks(doc)
    assert qt_exceptions == []


@pytest.fixture
def scene(doc : HdlSchematicDiagramDoc) -> DiagramScene:
    return doc._object


def _label(scene : DiagramScene, value : str, x : float, y : float) -> NetLabelItem:
    label = NetLabelItem(name="Name", value=value, pos=QPointF(x, y))
    scene.addItems([label], undoable=True)
    return label


def _wire(scene : DiagramScene, x1 : float, y1 : float, x2 : float, y2 : float) -> None:
    scene.addSegment(QPointF(x1, y1), QPointF(x2, y2), undoable=True)


def _wires(scene : DiagramScene) -> list[SegmentItem]:
    return [item for item in scene.items() if isinstance(item, SegmentItem)]


def _labels(scene : DiagramScene) -> list[NetLabelItem]:
    return [item for item in scene.items() if isinstance(item, NetLabelItem)]


def _touches(seg : SegmentItem, label : NetLabelItem) -> bool:
    """How the netlist used to decide, without its shortcuts."""
    line  = seg.sceneLine()
    point = label.getOriginHandle().scenePos()
    along = line.p2() - line.p1()
    to    = point - line.p1()
    len2  = QPointF.dotProduct(along, along)
    if len2 > 0.0:
        t = QPointF.dotProduct(to, along) / len2
        if t < 0.0 or t > 1.0:
            return False
        to -= along * t
    return label.name() == "Name" \
        and QPointF.dotProduct(to, to) <= (PITCH / 2) ** 2


def _assertMatchesScan(scene : DiagramScene) -> int:
    """Every lookup gives what a search of the whole scene gives.
    Returns how many times a label touches a wire."""
    labels = _labels(scene)
    listed = scene.netlist.netLabels()
    assert len(listed) == len(labels) and set(listed) == set(labels)
    count = 0
    for seg in _wires(scene):
        expected = {label for label in labels if _touches(seg, label)}
        found    = scene.netlist.labelsTouchingSegment(seg)
        assert len(found) == len(expected) and set(found) == expected
        for label in labels:
            assert scene.netlist.labelTouchesSegment(label, seg) \
                == (label in expected)
        count += len(expected)
    return count


def _nets(scene : DiagramScene) -> list[tuple[str, str | None, int]]:
    return sorted(
        (net.name or "", net.suffix, len(net.subnets))
        for net in scene.netlist.nets().values()
    )


@pytest.mark.parametrize("seed", range(4))
def test_lookups_match_a_search_of_the_scene(
    doc : HdlSchematicDiagramDoc, tmp_path : Path, seed : int
) -> None:
    scene = doc._object
    rng   = random.Random(seed)

    def spot() -> tuple[float, float]:
        return rng.randrange(0, 5) * 100.0, rng.randrange(0, 5) * 100.0

    def edit() -> None:
        labels = _labels(scene)
        kind   = rng.choice((
            "wire", "wire", "label", "label", "move", "turn", "origin",
            "rename", "delete", "undo", "redo",
        ))
        if kind == "wire":
            x, y   = spot()
            dx, dy = rng.choice(((100, 0), (0, 100), (200, 0), (100, 200)))
            _wire(scene, x, y, x + dx, y + dy)
        elif kind == "label":
            x, y = spot()
            _label(scene, rng.choice("abcd"), x + rng.choice((0, 50)), y)
        elif kind == "undo":
            scene.undo()
        elif kind == "redo":
            scene.redo()
        elif not labels:
            return
        elif kind == "move":
            offset = QPointF(rng.choice((-50, 0, 50, 100)), rng.choice((0, 100)))
            scene.editMove(rng.choice(labels), offset, undoable=True)
        elif kind == "turn":
            rng.choice(labels).setRotation(rng.choice((0.0, 90.0, 180.0)))
        elif kind == "origin":
            rng.choice(labels).setOrigin(
                rng.choice((RectHandleId.BOTTOM_LEFT, RectHandleId.TOP_RIGHT))
            )
        elif kind == "rename":
            rng.choice(labels).setValue(rng.choice("abcd"))
        elif kind == "delete":
            scene.editDelete(rng.choice(labels), undoable=True)

    for i in range(5):
        _wire(scene, 0, i * 100, 400, i * 100)
        _label(scene, "abcde"[i], 50, i * 100)
    scene.undo_stack.clear()
    touching = 0
    for _ in range(80):
        edit()
        touching += _assertMatchesScan(scene)
    assert touching > 50, "the test must cover labels that are on wires"

    path = tmp_path / "labels.dsn"
    assert doc.save(str(path))
    reopened = HdlSchematicDiagramDoc.load(str(path))
    assert reopened is not None
    try:
        _assertMatchesScan(reopened._object)
        assert _nets(reopened._object) == _nets(scene)
    finally:
        releaseUndoStacks(reopened)


def test_a_label_is_listed_only_by_the_scene_it_is_in(
    scene : DiagramScene
) -> None:
    other = DiagramScene(fresh=False)
    label = NetLabelItem(name="Name", value="a", pos=QPointF(0, 0))
    scene.addItem(label)
    assert scene.netlist.netLabels() == [label]
    other.addItem(label)  # Qt takes it out of the first scene
    assert scene.netlist.netLabels() == []
    assert other.netlist.netLabels() == [label]
    other.removeItem(label)
    assert other.netlist.netLabels() == []


def test_a_label_two_selected_wires_share_stays_until_both_go(
    scene : DiagramScene
) -> None:
    _wire(scene, 0, 0, 100, 0)
    _wire(scene, 100, 0, 100, 100)
    label = _label(scene, "a", 100, 0)
    scene.clearSelection()
    first, second = _wires(scene)
    first.setSelected(True)
    second.setSelected(True)
    assert label.isSelected()
    first.setSelected(False)
    assert label.isSelected()
    second.setSelected(False)
    assert not label.isSelected()


def test_deselecting_does_not_search_the_scene_for_every_pair_of_wires(
    scene : DiagramScene, monkeypatch : pytest.MonkeyPatch
) -> None:
    """Work rather than time, which depends on how busy the computer is. Each
    wire may look at every label and wire, but not at every pair of them."""
    from ConnectEd.widgets.graphics.scenes.diagram import netlist
    count = 30
    for i in range(count):
        _wire(scene, 0, i * 100, 100, i * 100)
        _label(scene, f"n{i}", 50, i * 100)
    scene.editSelectAll()
    assert len(scene.selectedItems()) >= 2 * count
    calls = 0
    real  = netlist._lineTouches

    def counted(*args) -> bool:
        nonlocal calls
        calls += 1
        return real(*args)

    monkeypatch.setattr(netlist, "_lineTouches", counted)
    scene.clearSelection()
    assert scene.selectedItems() == []
    assert 0 < calls <= 3 * count ** 2
