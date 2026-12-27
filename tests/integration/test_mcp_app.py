"""The real app serves its tools over MCP: launch it, edit a diagram, quit."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import httpx2
import pytest

from typing          import Any
from collections.abc import Iterator
from pathlib         import Path

from mcp import Client

from ConnectEd.core.settings    import SETTINGS_DIR_ENV
from mcp.client.streamable_http import streamable_http_client

_START_TIMEOUT = 60.0
_EXIT_TIMEOUT  = 20.0


def _freePort() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def app(tmp_path : Path) -> Iterator[tuple[subprocess.Popen, int, Path]]:
    """A running app serving MCP on a free port, with its own settings."""
    port = _freePort()
    env  = dict(os.environ)
    env[SETTINGS_DIR_ENV] = str(tmp_path)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(Path(__file__).resolve().parents[2]), env.get("PYTHONPATH", "")]
    )
    process = subprocess.Popen(
        [
            sys.executable, "-m", "ConnectEd.main",
            "--nosplash", "--dev", "--mcp", "--mcp-port", str(port),
        ],
        env    = env,
        cwd    = tmp_path,
        stdout = subprocess.DEVNULL,
        stderr = subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + _START_TIMEOUT
        while not (tmp_path / "mcp-server.json").is_file():
            assert process.poll() is None, "the app exited before serving"
            assert time.monotonic() < deadline, "the app did not start serving"
            time.sleep(0.2)
        yield process, port, tmp_path
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()


def _run(port : int, token : str, work : Any) -> Any:
    async def run() -> Any:
        http = httpx2.AsyncClient(headers={"Authorization" : f"Bearer {token}"}, timeout=60.0)
        url  = f"http://127.0.0.1:{port}/mcp"
        async with http, Client(streamable_http_client(url, http_client=http)) as client:
            return await work(client)
    return asyncio.run(run())


async def _call(client : Client, tool_ : str, **arguments : Any) -> dict[str, Any]:
    result = await client.call_tool(tool_, arguments)
    fields = json.loads(result.content[0].text)
    assert fields["ok"] is True, f"{tool_}: {fields}"
    assert "uncaught_errors" not in fields, f"{tool_}: {fields}"
    return fields


def test_edit_a_diagram_over_mcp(app : tuple[subprocess.Popen, int, Path]) -> None:
    process, port, settings_dir = app
    token = (settings_dir / "mcp-token").read_text(encoding="ascii").strip()
    assert json.loads((settings_dir / "mcp-server.json").read_text())["port"] == port

    async def work(client : Client) -> None:
        names = {tool.name for tool in (await client.list_tools()).tools}
        assert {"add_port", "add_wire", "get_netlist", "save_document", "quit"} <= names

        doc  = await _call(client, "new_document")
        view = doc["views"][0]["ref"]
        a    = await _call(client, "add_port", view=view, name="a", direction="in",  x=100, y=100)
        y    = await _call(client, "add_port", view=view, name="y", direction="out", x=300, y=100)
        await _call(client, "add_wire", view=view, points=[{"item" : a["ref"]}, {"item" : y["ref"]}])
        nets = (await _call(client, "get_netlist", view=view))["nets"]
        assert [len(net["connections"]) for net in nets] == [2]
        assert [net["name"] for net in nets] == ["a"], "an input port beats an output port"
        await _call(client, "set_properties", view=view, items=[a["ref"]], properties={"Name" : "b"})
        nets = (await _call(client, "get_netlist", view=view))["nets"]
        assert [net["name"] for net in nets] == ["b"], "renamed with its port"

        # A form feed cannot be saved, so it becomes a space (review December #68).
        await _call(client, "add_text", view=view, text="page\x0cone", x=100, y=300)

        path = str(settings_dir / "wired.dsn")
        await _call(client, "save_document", document=doc["ref"], path=path)
        assert "page one" in Path(path).read_text(encoding="utf-8")

        uris = [str(r.uri) for r in (await client.list_resources()).resources]
        xml  = next(uri for uri in uris if uri.endswith("/xml"))
        text = (await client.read_resource(xml)).contents[0].text
        assert "<ConnectEd>" in text and "Port" in text

        shot = await client.call_tool("screenshot", {"view" : view, "fit" : True})
        assert "image" in [content.type for content in shot.content]

        assert (await _call(client, "get_errors"))["errors"] == []
        await _call(client, "quit")

    _run(port, token, work)
    process.wait(timeout=_EXIT_TIMEOUT)
    assert not (settings_dir / "mcp-server.json").exists(), "the instance record was left behind"


def test_edit_menu_selection_actions(app : tuple[subprocess.Popen, int, Path]) -> None:
    """Edit > Select All and Select Area, and Rotate while placing a tap, run
    without error when chosen from the menus (review §3 #6)."""
    process, port, settings_dir = app
    token = (settings_dir / "mcp-token").read_text(encoding="ascii").strip()

    async def work(client : Client) -> None:
        doc  = await _call(client, "new_document")
        view = doc["views"][0]["ref"]
        a    = await _call(client, "add_port", view=view, name="a", direction="in",  x=100, y=100)
        y    = await _call(client, "add_port", view=view, name="y", direction="out", x=300, y=100)
        await _call(client, "add_wire", view=view, points=[{"item" : a["ref"]}, {"item" : y["ref"]}])
        await _call(client, "select_items", view=view, items=[])
        assert (await _call(client, "get_selection", view=view))["items"] == []

        enabled = {
            action["name"] for action in (await _call(client, "list_actions"))["actions"]
            if action["enabled"]
        }
        assert {"editSelectAll", "editSelectArea", "placeTap", "editRotateCW"} <= enabled

        await _call(client, "invoke_action", name="editSelectAll")
        kinds = [item["kind"] for item in (await _call(client, "get_selection", view=view))["items"]]
        assert len(kinds) >= 3, f"both ports and their wire are selected: {kinds}"
        assert (await _call(client, "get_errors"))["errors"] == []

        # Select Area waits for the marquee; Cancel leaves it.
        await _call(client, "invoke_action", name="editSelectArea")
        await _call(client, "invoke_action", name="editCancel")
        assert (await _call(client, "get_selection", view=view))["items"] == []

        # Rotate while the Tap tool is active.
        await _call(client, "invoke_action", name="placeTap")
        await _call(client, "invoke_action", name="editRotateCW")
        await _call(client, "invoke_action", name="editRotateCCW")
        await _call(client, "invoke_action", name="editCancel")

        # Undo, and an edit by a tool, end the Tap tool and leave no tap
        # behind. Undo leaves the wire alone (review December #48).
        async def kinds() -> list[str]:
            items = (await _call(client, "get_items", view=view))["items"]
            return sorted(item["kind"] for item in items)
        before = await kinds()
        await _call(client, "invoke_action", name="placeTap")
        assert len(await kinds()) == len(before) + 1
        await _call(client, "invoke_action", name="editUndo")
        assert await kinds() == before
        await _call(client, "invoke_action", name="placeTap")
        await _call(client, "undo", view=view)
        await _call(client, "redo", view=view)
        assert await kinds() == before

        assert (await _call(client, "get_errors"))["errors"] == []
        await _call(client, "quit")

    _run(port, token, work)
    process.wait(timeout=_EXIT_TIMEOUT)


def test_request_without_the_token_is_refused(app : tuple[subprocess.Popen, int, Path]) -> None:
    _process, port, _settings_dir = app
    request = {"jsonrpc" : "2.0", "id" : 1, "method" : "tools/list"}
    headers = {"Accept" : "application/json, text/event-stream"}
    url     = f"http://127.0.0.1:{port}/mcp"
    assert httpx2.post(url, json=request, headers=headers).status_code == 401
    headers["Authorization"] = "Bearer wrong"
    assert httpx2.post(url, json=request, headers=headers).status_code == 401
    # A page on another site cannot reach the server through the browser.
    headers["Origin"] = "http://evil.example"
    assert httpx2.post(url, json=request, headers=headers).status_code in (401, 403)


def test_view_menu_grid_actions(app : tuple[subprocess.Popen, int, Path]) -> None:
    """View > Grid Display and Grid Snap run without error (review December #51)."""
    process, port, settings_dir = app
    token = (settings_dir / "mcp-token").read_text(encoding="ascii").strip()

    async def work(client : Client) -> None:
        async def checked(name : str) -> bool:
            actions = (await _call(client, "list_actions"))["actions"]
            return next(a["checked"] for a in actions if a["name"] == name)

        await _call(client, "new_document")
        for name in ("viewGridDisplay", "viewGridSnap"):
            before = await checked(name)
            await _call(client, "invoke_action", name=name)
            assert await checked(name) is not before
            await _call(client, "invoke_action", name=name)
            assert await checked(name) is before
        assert (await _call(client, "get_errors"))["errors"] == []
        await _call(client, "quit")

    _run(port, token, work)
    process.wait(timeout=_EXIT_TIMEOUT)
