"""Unit tests for the MCP server: tool listing and result conversion."""

import asyncio
import json
import jsonschema

from concurrent.futures import Future

from mcp import Client

from ConnectEd.ai.tools      import allToolSpecs
from ConnectEd.ai.mcp.server import buildServer, listTools, toCallToolResult


class _Bridge:
    """Stands in for GuiBridge: answers at once, or never."""

    def __init__(self, result : str | None = None, error : Exception | None = None):
        self.result = result
        self.error  = error
        self.calls  : list[tuple[str, dict]] = []

    def submit(self, name : str, arguments : dict) -> Future:
        self.calls.append((name, arguments))
        future : Future = Future()
        if self.error is not None:
            future.set_exception(self.error)
        elif self.result is not None:
            future.set_result(self.result)
        return future


def _callTool(bridge : _Bridge, name : str, arguments : dict, timeout : float = 5.0):
    async def run():
        server = buildServer(bridge, timeout)  # type: ignore[arg-type]
        async with Client(server) as client:
            return await client.call_tool(name, arguments)
    return asyncio.run(run())


def test_list_tools_matches_the_registry() -> None:
    tools = listTools()
    assert [tool.name for tool in tools] == [spec.name for spec in allToolSpecs()]
    for tool in tools:
        assert tool.description
        jsonschema.Draft202012Validator.check_schema(tool.input_schema)


def test_write_tools_are_not_read_only() -> None:
    hints = {tool.name : tool.annotations.read_only_hint for tool in listTools()}
    assert hints["get_sheet"] is True
    assert hints["add_text"] is False


def test_developer_tools_need_developer_mode(monkeypatch) -> None:
    from ConnectEd.core import args
    assert "screenshot" not in [tool.name for tool in listTools()]
    monkeypatch.setattr(args, "_known_args", args.parser.parse_known_args(["--dev"])[0])
    assert "screenshot" in [tool.name for tool in listTools()]


def test_ok_result_is_text() -> None:
    result = toCallToolResult('{"ok": true, "ref": "item:1"}')
    assert result.is_error is False
    assert [content.type for content in result.content] == ["text"]
    assert json.loads(result.content[0].text) == {"ok" : True, "ref" : "item:1"}


def test_failed_result_is_an_error() -> None:
    result = toCallToolResult('{"ok": false, "error": "no"}')
    assert result.is_error is True


def test_image_field_becomes_image_content() -> None:
    result = toCallToolResult(json.dumps({
        "ok"    : True,
        "width" : 2,
        "image" : {"mime_type" : "image/png", "data" : "QUJD"},
    }))
    assert [content.type for content in result.content] == ["text", "image"]
    assert json.loads(result.content[0].text) == {"ok" : True, "width" : 2}
    assert result.content[1].data == "QUJD"
    assert result.content[1].mime_type == "image/png"


def test_call_goes_through_the_bridge() -> None:
    bridge = _Bridge(result='{"ok": true}')
    result = _callTool(bridge, "get_sheet", {"view" : "view:1"})
    assert result.is_error is False
    assert bridge.calls == [("get_sheet", {"view" : "view:1"})]


def test_bridge_exception_is_an_error_result() -> None:
    result = _callTool(_Bridge(error=RuntimeError("boom")), "get_sheet", {})
    assert result.is_error is True
    assert "boom" in json.loads(result.content[0].text)["error"]


def test_call_that_never_finishes_times_out() -> None:
    result = _callTool(_Bridge(), "get_sheet", {}, timeout=0.05)
    assert result.is_error is True
    assert "did not finish" in json.loads(result.content[0].text)["error"]


def test_prompt_is_complete_text_for_an_outside_agent() -> None:
    from ConnectEd.ai.mcp.server import promptText
    text = promptText()
    assert "{" not in text, "an unfilled placeholder is served to the client"
    assert "edit lock" not in text and "this chat" not in text


def test_tools_that_change_what_the_user_sees_are_not_read_only(monkeypatch) -> None:
    from ConnectEd.core import args
    monkeypatch.setattr(args, "_known_args", args.parser.parse_known_args(["--dev"])[0])
    tools = {tool.name : tool.annotations for tool in listTools()}
    for name in ("select_items", "activate_view", "screenshot"):
        assert tools[name].read_only_hint is False, name
    assert tools["get_selection"].read_only_hint is True
    assert tools["quit"].destructive_hint is True
    assert tools["quit"].read_only_hint is False


def test_instructions_carry_the_conventions_and_fit() -> None:
    from ConnectEd.ai.mcp.instructions import INSTRUCTIONS, MAX_INSTRUCTIONS_CHARS
    server = buildServer(_Bridge())  # type: ignore[arg-type]
    assert server.instructions == INSTRUCTIONS
    assert len(INSTRUCTIONS) <= MAX_INSTRUCTIONS_CHARS
    for needed in ("get_active_view", "10-unit grid", "[7:0]", "get_netlist", "undo"):
        assert needed in INSTRUCTIONS, needed
    # Every tool it names exists.
    names = {spec.name for spec in allToolSpecs()}
    for word in ("get_active_view", "list_documents", "get_sheet", "get_items",
                 "get_item_details", "get_netlist", "undo"):
        assert word in names, word


def test_a_listening_client_hears_that_the_resources_changed() -> None:
    from mcp.shared.subscriptions import ResourcesListChanged

    from ConnectEd.ai.mcp.changes import ResourceChanges

    changes = ResourceChanges()
    changes.announce()  # nobody listening yet: nothing happens

    async def run():
        server = buildServer(_Bridge(), 5.0, changes)  # type: ignore[arg-type]
        async with Client(server) as client:
            assert client.server_capabilities.resources.list_changed is True
            async with client.listen(resources_list_changed=True) as sub:
                # As the app does it: from another thread.
                await asyncio.to_thread(changes.announce)
                async for event in sub:
                    return event
    event = asyncio.run(asyncio.wait_for(run(), 10))
    assert isinstance(event, ResourcesListChanged)
