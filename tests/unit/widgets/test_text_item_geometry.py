"""
Parented Label geometry matrix: 144×144 permutation grid on DiagramScene.

Builds the full matrix in memory, validates geometry, XML round-trip, and growth.
No committed golden design file — suitable for CI (~few minutes).

Optional: save a viewable design::

    pytest tests/unit/widgets/test_text_item_geometry.py --save-dsn text_permutations.sch.hdl.ce
"""

from __future__ import annotations

import logging
import tempfile
import pytest

from pathlib import Path

from ConnectEd.app import ConnectEdApp

from ConnectEd.core.session  import Session
from ConnectEd.core.settings import Settings

from tests.unit.widgets.text_geometry_helpers import (
    CAPTION,
    GRID,
    LONG,
    TextCase,
    TextGeometry,
    assert_geometry,
    build_design,
    case_label,
    collect_cases_from_scene,
    measure,
)

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

pytestmark = [
    pytest.mark.slow,  # about 11 minutes: 20,736 labelled polylines
    pytest.mark.usefixtures("connect_ed_app"),
]


@pytest.fixture(scope="module")
def connect_ed_app(_connect_ed_app_instance : ConnectEdApp) -> ConnectEdApp:
    # Module scope: the matrix below is built once for all tests here.
    app = _connect_ed_app_instance
    app.setSettings(Settings())
    app.setLogger(logging.getLogger("test"))
    app.setSession(Session())
    return app


@pytest.fixture(scope="module")
def text_matrix(
    connect_ed_app : ConnectEdApp,
    request        : pytest.FixtureRequest,
) -> tuple[HdlSchematicDiagramDoc, list[TextCase], dict[tuple[int, int], TextGeometry]]:
    node = build_design()
    save_path = request.config.getoption("--save-dsn")
    if save_path is not None:
        path = Path(save_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        node.save(str(path))

    cases = collect_cases_from_scene(node._object)
    assert len(cases) == GRID * GRID
    reference : dict[tuple[int, int], TextGeometry] = {}
    for case in cases:
        try:
            reference[(case.row, case.col)] = assert_geometry(case.label)
        except AssertionError as exc:
            raise AssertionError(f"{case_label(case)}: {exc}") from exc
    return node, cases, reference


def test_matrix_short_geometry(
    text_matrix : tuple[HdlSchematicDiagramDoc, list[TextCase], dict[tuple[int, int], TextGeometry]],
) -> None:
    _node, cases, reference = text_matrix
    assert len(cases) == len(reference) == GRID * GRID


def test_matrix_xml_roundtrip(
    text_matrix : tuple[HdlSchematicDiagramDoc, list[TextCase], dict[tuple[int, int], TextGeometry]],
) -> None:
    node, _cases, reference = text_matrix
    with tempfile.NamedTemporaryFile(suffix=".sch.hdl.ce", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        node.save(str(tmp_path))
        reloaded = HdlSchematicDiagramDoc.load(str(tmp_path))
        assert reloaded is not None
        reloaded_cases = collect_cases_from_scene(reloaded._object)
        assert len(reloaded_cases) == len(reference)

        for case in reloaded_cases:
            key = (case.row, case.col)
            try:
                after = assert_geometry(case.label)
                assert after.matches(reference[key]), case_label(case)
            except AssertionError as exc:
                raise AssertionError(f"{case_label(case)}: {exc}") from exc
    finally:
        tmp_path.unlink(missing_ok=True)


def test_matrix_caption_growth(
    text_matrix : tuple[HdlSchematicDiagramDoc, list[TextCase], dict[tuple[int, int], TextGeometry]],
) -> None:
    _node, cases, _reference = text_matrix
    for case in cases:
        short_geom = measure(case.label)
        case.poly.properties[CAPTION].setValue(LONG)
        long_geom = assert_geometry(case.label)
        assert long_geom.text == LONG, case_label(case)
        assert long_geom.width >= short_geom.width, case_label(case)
        assert long_geom.origin_scene.x() == pytest.approx(
            short_geom.origin_scene.x(), abs=0.5
        ), case_label(case)
        assert long_geom.origin_scene.y() == pytest.approx(
            short_geom.origin_scene.y(), abs=0.5
        ), case_label(case)
