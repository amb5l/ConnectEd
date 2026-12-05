"""The MCP face of the AI tools. All protocol code lives here.

The tool list comes from the tool registry at run time, so this uses the SDK's
low-level ``Server`` with handlers, not decorators.
"""

from __future__ import annotations

import asyncio
import json
import mcp_types as types

from typing import Any

from mcp.server.lowlevel import Server

from ...core.defs import APP_NAME

from ..tools import allToolSpecs, writeToolNames

from .bridge import GuiBridge

CALL_TIMEOUT = 30.0  # seconds a tool call may take on the GUI thread

_INSTRUCTIONS = (
    f"Tools for editing diagrams in the running {APP_NAME} application. "
    "Start with get_active_view; most tools take the view ref it returns. "
    "Coordinates are scene coordinates; get_sheet gives the sheet's size."
)


def listTools() -> list[types.Tool]:
    write_names = writeToolNames()
    return [
        types.Tool(
            name         = spec.name,
            description  = spec.description,
            input_schema = spec.parameters,
            annotations  = types.ToolAnnotations(
                read_only_hint = spec.name not in write_names,
            ),
        )
        for spec in allToolSpecs()
    ]


def toCallToolResult(text : str) -> types.CallToolResult:
    """Convert a tool's JSON result. ``"ok": false`` becomes an MCP error.

    A top-level ``"image"`` field, ``{"mime_type", "data"}`` with base64 data,
    is sent as image content and removed from the text.
    """
    content : list[Any] = []
    is_error = False
    try:
        fields = json.loads(text)
    except ValueError:
        fields = None
    if isinstance(fields, dict):
        is_error = fields.get("ok") is False
        image = fields.get("image")
        if isinstance(image, dict) and "data" in image and "mime_type" in image:
            del fields["image"]
            text = json.dumps(fields)
            content.append(types.ImageContent(
                type      = "image",
                data      = image["data"],
                mime_type = image["mime_type"],
            ))
    content.insert(0, types.TextContent(type="text", text=text))
    return types.CallToolResult(content=content, is_error=is_error)


def _errorResult(message : str) -> types.CallToolResult:
    return toCallToolResult(json.dumps({"ok" : False, "error" : message}))


def buildServer(
    bridge  : GuiBridge,
    timeout : float = CALL_TIMEOUT,
) -> Server[Any]:
    async def onListTools(
        ctx    : Any,
        params : types.PaginatedRequestParams | None,
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=listTools())

    async def onCallTool(
        ctx    : Any,
        params : types.CallToolRequestParams,
    ) -> types.CallToolResult:
        future = bridge.submit(params.name, dict(params.arguments or {}))
        try:
            text = await asyncio.wait_for(asyncio.wrap_future(future), timeout)
        except TimeoutError:
            return _errorResult(
                f"{params.name} did not finish within {timeout:g} s. "
                f"{APP_NAME} may be busy or showing a dialog."
            )
        except Exception as e:
            return _errorResult(f"{type(e).__name__}: {e}")
        return toCallToolResult(text)

    return Server(
        APP_NAME,
        instructions  = _INSTRUCTIONS,
        on_list_tools = onListTools,
        on_call_tool  = onCallTool,
    )
