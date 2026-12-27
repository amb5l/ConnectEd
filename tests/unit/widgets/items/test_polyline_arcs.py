"""A polyline's arcs stay on their segments (review December #34)."""

from __future__ import annotations

import pytest

from PyQt6.QtCore import QPointF

from ConnectEd.app import ConnectEdApp

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.polyline import PolylineItem


Shape = tuple[bool, QPointF, list[QPointF], list[float | None]]


def _polyline(closing : float | None, closed : bool) -> PolylineItem:
    item = PolylineItem(QPointF(100, 100), fresh=False)
    item.addVertex(QPointF(150, 100), 90.0)
    item.addVertex(QPointF(150, 160))
    item.addVertex(QPointF(100, 160), -45.0)
    if closed:
        item.close(closing)
    return item


def _shape(item : PolylineItem) -> Shape:
    return (
        item.closed(),
        item.pos(),
        [vertex.pos() for vertex in item.vertices()],
        [segment.sweep() for segment in item._segments],
    )


@pytest.mark.parametrize("closed, closing", [(False, None), (True, None), (True, 60.0)])
def test_arcs_survive_saving_and_cloning(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    tmp_path,
    closed         : bool,
    closing        : float | None,
) -> None:
    doc  = HdlSchematicDiagramDoc("arcs")
    item = _polyline(closing, closed)
    expected = _shape(item)
    assert expected[3] == [90.0, None, -45.0] + ([closing] if closed else [])
    assert _shape(item.clone()) == expected

    doc._object.addItem(item)
    for i in range(2):  # the arcs moved on by one each time
        path = str(tmp_path / f"arcs{i}.sch.hdl.ce")
        assert doc.save(path)
        loaded = HdlSchematicDiagramDoc.load(path)
        assert loaded is not None
        doc = loaded
        [item] = [i for i in doc._object.items() if isinstance(i, PolylineItem)]
        assert _shape(item) == expected
        assert _shape(item.clone()) == expected
    assert qt_exceptions == []
