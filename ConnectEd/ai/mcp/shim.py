"""``connected-mcp``: lets a stdio-only MCP client reach the running app.

The MCP client starts this as a subprocess and talks to it over stdin and
stdout. Each request is relayed over HTTP to the server inside ConnectEd,
which is found through the instance file the app writes. Nothing is kept
between requests, so the app can be closed and started again underneath.

The shim never starts ConnectEd. While the app is not running it still
answers: the tool list comes from a copy saved on the last successful
request, and a tool call returns an error that says what to do.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import httpx2
import mcp_types as types

from typing          import Any
from collections.abc import AsyncIterator
from contextlib      import asynccontextmanager

from mcp import Client, MCPError

from mcp.client.streamable_http import streamable_http_client
from mcp.server.lowlevel        import Server
from mcp.server.stdio           import stdio_server

from ...core.defs import APP_NAME

from .auth         import dataDir, readInstance, tokenPath
from .instructions import INSTRUCTIONS

TOOLS_CACHE_FILENAME = "mcp-tools.json"

_HTTP_TIMEOUT = 330.0  # above the server's longest wait for the user

NOT_RUNNING = (
    f"{APP_NAME} is not running, or its MCP server is off. Start {APP_NAME} "
    "and turn on AI > MCP Server, then try again."
)


_NOT_RUNNING_CODE = -32000  # JSON-RPC: a server-defined error


class AppNotRunning(MCPError):  # noqa: N818 (a state, as the client reads it)
    """Reaches the client as an error that says how to start the app."""

    def __init__(self) -> None:
        super().__init__(_NOT_RUNNING_CODE, NOT_RUNNING)


@asynccontextmanager
async def appClient(port : int | None = None) -> AsyncIterator[Client]:
    """A client connected to the running app, for one request.

    Raises ``AppNotRunning`` if there is no app to connect to.
    """
    if port is None:
        if (instance := readInstance()) is None:
            raise AppNotRunning()
        port = instance["port"]
    try:
        token = tokenPath().read_text(encoding="ascii").strip()
    except OSError:
        raise AppNotRunning() from None
    http = httpx2.AsyncClient(
        headers = {"Authorization" : f"Bearer {token}"},
        timeout = _HTTP_TIMEOUT,
    )
    url = f"http://127.0.0.1:{port}/mcp"
    entered = False
    try:
        async with http, Client(streamable_http_client(url, http_client=http)) as client:
            entered = True
            yield client
    except Exception as e:
        # Before the connection is up, any failure means there is no app
        # there. After that, the error belongs to the request itself.
        if entered or isinstance(e, AppNotRunning):
            raise
        raise AppNotRunning() from e


def _saveTools(result : types.ListToolsResult) -> None:
    try:
        path = dataDir() / TOOLS_CACHE_FILENAME
        path.write_text(result.model_dump_json(by_alias=True), encoding="utf-8")
    except OSError:
        pass  # the cache is a convenience


def _savedTools() -> types.ListToolsResult | None:
    try:
        text = (dataDir() / TOOLS_CACHE_FILENAME).read_text(encoding="utf-8")
        return types.ListToolsResult.model_validate_json(text)
    except (OSError, ValueError):
        return None


def buildShim(port : int | None = None) -> Server[Any]:
    async def onListTools(ctx : Any, params : Any) -> types.ListToolsResult:
        try:
            async with appClient(port) as client:
                result = await client.list_tools()
        except AppNotRunning:
            # A client often lists tools once, at start-up. An empty list
            # then would hide the tools for the whole session.
            if (saved := _savedTools()) is not None:
                return saved
            raise
        _saveTools(result)
        return result

    async def onCallTool(
        ctx    : Any,
        params : types.CallToolRequestParams,
    ) -> types.CallToolResult:
        try:
            async with appClient(port) as client:
                return await client.call_tool(
                    params.name,
                    dict(params.arguments or {}),
                    read_timeout_seconds = _HTTP_TIMEOUT,
                )
        except AppNotRunning:
            text = json.dumps({"ok" : False, "error" : NOT_RUNNING})
            return types.CallToolResult(
                content  = [types.TextContent(type="text", text=text)],
                is_error = True,
            )

    async def onListResources(ctx : Any, params : Any) -> types.ListResourcesResult:
        try:
            async with appClient(port) as client:
                return await client.list_resources()
        except AppNotRunning:
            return types.ListResourcesResult(resources=[])

    async def onReadResource(
        ctx    : Any,
        params : types.ReadResourceRequestParams,
    ) -> types.ReadResourceResult:
        async with appClient(port) as client:
            return await client.read_resource(str(params.uri))

    async def onListPrompts(ctx : Any, params : Any) -> types.ListPromptsResult:
        try:
            async with appClient(port) as client:
                return await client.list_prompts()
        except AppNotRunning:
            return types.ListPromptsResult(prompts=[])

    async def onGetPrompt(
        ctx    : Any,
        params : types.GetPromptRequestParams,
    ) -> types.GetPromptResult:
        async with appClient(port) as client:
            return await client.get_prompt(params.name, params.arguments)

    return Server(
        APP_NAME,
        # The app's own instructions, since the client never hears those.
        instructions      = (
            f"{INSTRUCTIONS}\n\n{APP_NAME} must be running with its MCP "
            "server on (AI > MCP Server)."
        ),
        on_list_tools     = onListTools,
        on_call_tool      = onCallTool,
        on_list_resources = onListResources,
        on_read_resource  = onReadResource,
        on_list_prompts   = onListPrompts,
        on_get_prompt     = onGetPrompt,
    )


async def serve(port : int | None = None) -> None:
    server = buildShim(port)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        prog        = "connected-mcp",
        description = f"Relay MCP over stdio to the running {APP_NAME}.",
    )
    parser.add_argument(
        "--port",
        type    = int,
        metavar = "PORT",
        help    = f"port of the {APP_NAME} MCP server (default: the instance last started)",
    )
    asyncio.run(serve(parser.parse_args().port))


if __name__ == "__main__":
    main()
