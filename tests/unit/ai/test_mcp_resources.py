"""MCP resources: each open document as XML and, for a diagram, its netlist."""

import json
import logging
import pytest

from typing          import Any
from types           import SimpleNamespace
from collections.abc import Iterator

from ConnectEd.app import ConnectEdApp

from ConnectEd.ai.mcp        import McpService
from ConnectEd.ai.refs       import RefRegistry
from ConnectEd.core.session  import Session
from ConnectEd.core.settings import Settings

from ConnectEd.ai.mcp.resources import listResources, readResource

from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene


class _Doc:
    """Stands in for an open document that holds a diagram."""

    def __init__(self, scene : DiagramScene) -> None:
        self._object = scene

    def name(self) -> str:
        return "adder"

    def toXml(self, xw : Any) -> None:
        self._object.toXml(xw)


@pytest.fixture
def doc(_connect_ed_app_instance : ConnectEdApp, monkeypatch) -> Iterator[_Doc]:
    app = _connect_ed_app_instance
    app.setSettings(Settings())
    app.setLogger(logging.getLogger("test"))
    app.setSession(Session())
    scene = DiagramScene(fresh=False)
    doc   = _Doc(scene)
    monkeypatch.setattr(
        "ConnectEd.app.session",
        lambda : SimpleNamespace(openDocs=lambda : [doc]),
    )
    yield doc
    scene.undo_stack.clear()


def test_a_diagram_offers_xml_and_netlist(doc : _Doc) -> None:
    resources = listResources(RefRegistry())
    assert [(r.uri, r.mime_type) for r in resources] == [
        ("connected://doc/1/xml",     "application/xml"),
        ("connected://doc/1/netlist", "application/json"),
    ]
    assert all("adder" in r.name for r in resources)


def test_xml_is_the_saved_form(doc : _Doc) -> None:
    registry = RefRegistry()
    listResources(registry)
    mime, text = readResource(registry, "connected://doc/1/xml")
    assert mime == "application/xml"
    assert text.startswith("<?xml") and "<ConnectEd" in text
    assert chr(13) not in text


def test_netlist_is_json(doc : _Doc) -> None:
    registry = RefRegistry()
    listResources(registry)
    mime, text = readResource(registry, "connected://doc/1/netlist")
    assert mime == "application/json"
    assert json.loads(text) == {"nets" : []}


@pytest.mark.parametrize("uri", [
    "connected://doc/7/xml",        # no such document
    "connected://doc/1/source",     # no such form
    "file:///etc/passwd",           # not ours
    "connected://doc/1/xml/../..",  # nothing after the form
])
def test_unknown_resource_is_refused(doc : _Doc, uri : str) -> None:
    registry = RefRegistry()
    listResources(registry)
    with pytest.raises(ValueError):
        readResource(registry, uri)


def test_client_config_names_the_url_and_token() -> None:
    service = SimpleNamespace(_token="secret", url=lambda : "http://127.0.0.1:8427/mcp")
    config  = json.loads(McpService.clientConfig(service))  # type: ignore[arg-type]
    assert config == {"mcpServers" : {"connected" : {
        "type"    : "http",
        "url"     : "http://127.0.0.1:8427/mcp",
        "headers" : {"Authorization" : "Bearer secret"},
    }}}
