"""The stdio shim relays each request to the app, and copes without one."""

import asyncio
import json
import pytest

from concurrent.futures import Future
from contextlib         import asynccontextmanager

from mcp import Client, MCPError

from ConnectEd.ai.mcp        import shim
from ConnectEd.core.settings import SETTINGS_DIR_ENV

from ConnectEd.ai.mcp.server import buildServer


class _Bridge:
    def submit(self, name : str, arguments : dict) -> Future:
        future : Future = Future()
        future.set_result(json.dumps({"ok" : True, "tool" : name, **arguments}))
        return future


@pytest.fixture
def data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv(SETTINGS_DIR_ENV, str(tmp_path))
    return tmp_path


def _appIsRunning(monkeypatch) -> None:
    """Connect the shim to an in-process server instead of over HTTP."""
    @asynccontextmanager
    async def appClient(port=None):
        async with Client(buildServer(_Bridge(), 5.0)) as client:  # type: ignore[arg-type]
            yield client
    monkeypatch.setattr(shim, "appClient", appClient)


def _withShim(work):
    async def run():
        async with Client(shim.buildShim()) as client:
            return await work(client)
    return asyncio.run(run())


def test_call_is_relayed_to_the_app(data_dir, monkeypatch) -> None:
    _appIsRunning(monkeypatch)
    result = _withShim(lambda client : client.call_tool("get_sheet", {"view" : "view:1"}))
    assert result.is_error is False
    assert json.loads(result.content[0].text) == {
        "ok" : True, "tool" : "get_sheet", "view" : "view:1",
    }


def test_call_without_the_app_says_how_to_start_it(data_dir) -> None:
    result = _withShim(lambda client : client.call_tool("get_sheet", {"view" : "view:1"}))
    assert result.is_error is True
    assert json.loads(result.content[0].text) == {"ok" : False, "error" : shim.NOT_RUNNING}


def test_tool_list_is_remembered_for_when_the_app_is_closed(data_dir, monkeypatch) -> None:
    with monkeypatch.context() as running:
        _appIsRunning(running)
        live = _withShim(lambda client : client.list_tools())
    assert live.tools and (data_dir / shim.TOOLS_CACHE_FILENAME).is_file()
    saved = _withShim(lambda client : client.list_tools())
    assert [tool.name for tool in saved.tools] == [tool.name for tool in live.tools]


def test_tool_list_without_app_or_cache_is_an_error(data_dir) -> None:
    async def listTools(client : Client) -> str:
        with pytest.raises(MCPError) as failure:
            await client.list_tools()
        return str(failure.value)
    assert _withShim(listTools) == shim.NOT_RUNNING


def test_reading_a_resource_without_the_app_says_how_to_start_it(data_dir) -> None:
    async def read(client : Client) -> str:
        with pytest.raises(MCPError) as failure:
            await client.read_resource("connected://doc/1/xml")
        return str(failure.value)
    assert _withShim(read) == shim.NOT_RUNNING


def test_resources_and_prompts_are_empty_without_the_app(data_dir) -> None:
    assert _withShim(lambda client : client.list_resources()).resources == []
    assert _withShim(lambda client : client.list_prompts()).prompts == []


def test_stale_instance_record_counts_as_not_running(data_dir) -> None:
    # A record left by an app that died: nothing listens on the port.
    (data_dir / "mcp-server.json").write_text('{"port": 9, "pid": 1}', encoding="ascii")
    (data_dir / "mcp-token").write_text("token", encoding="ascii")

    async def connect() -> None:
        async with shim.appClient():
            pass
    with pytest.raises(shim.AppNotRunning):
        asyncio.run(connect())


def test_shim_gives_the_same_instructions_as_the_app() -> None:
    from ConnectEd.ai.mcp.instructions import INSTRUCTIONS
    assert shim.buildShim().instructions.startswith(INSTRUCTIONS)
