"""The MCP face of the AI tools. All protocol code lives here.

The tool list comes from the tool registry at run time, so this uses the SDK's
low-level ``Server`` with handlers, not decorators.
"""

from __future__ import annotations

import asyncio
import json
import mcp_types as types

from typing  import Any
from pathlib import Path

from mcp.server.lowlevel import Server

from ...core.defs import APP_NAME

from ..tools import allToolSpecs, destructiveToolNames, readOnlyToolNames

from .bridge       import GuiBridge
from .changes      import ResourceChanges
from .instructions import INSTRUCTIONS
from .names        import PROMPT_NAME
from .resources    import listResources, readResource

CALL_TIMEOUT    = 30.0   # seconds a tool call may take on the GUI thread
CONFIRM_TIMEOUT = 300.0  # the same, for a tool that may wait for the user

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompt.md"

def listTools() -> list[types.Tool]:
    read_only_names   = readOnlyToolNames()
    destructive_names = destructiveToolNames()
    return [
        types.Tool(
            name         = spec.name,
            description  = spec.description,
            input_schema = spec.parameters,
            annotations  = types.ToolAnnotations(
                read_only_hint   = spec.name in read_only_names,
                destructive_hint = spec.name in destructive_names,
                open_world_hint  = False,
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


def promptText() -> str:
    """How to edit diagrams well: concepts and conventions, from ai/prompt.md."""
    return _PROMPT_PATH.read_text(encoding="utf-8")


def buildServer(
    bridge  : GuiBridge,
    timeout : float = CALL_TIMEOUT,
    changes : ResourceChanges | None = None,
) -> Server[Any]:
    """``changes`` is how the app tells listening clients that the list of
    resources changed. Without it, nothing is announced."""
    if changes is None:
        changes = ResourceChanges()

    async def onGui(work : Any) -> Any:
        """Run ``work`` on the GUI thread and wait for its result."""
        return await asyncio.wait_for(
            asyncio.wrap_future(bridge.run(work)), timeout
        )

    async def onListTools(
        ctx    : Any,
        params : types.PaginatedRequestParams | None,
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=listTools())

    async def onCallTool(
        ctx    : Any,
        params : types.CallToolRequestParams,
    ) -> types.CallToolResult:
        # A destructive tool may be waiting for the user to answer a dialog.
        limit = timeout
        if params.name in destructiveToolNames():
            limit = max(timeout, CONFIRM_TIMEOUT)
        future = bridge.submit(params.name, dict(params.arguments or {}))
        try:
            text = await asyncio.wait_for(asyncio.wrap_future(future), limit)
        except TimeoutError:
            return _errorResult(
                f"{params.name} did not finish within {limit:g} s. "
                f"{APP_NAME} may be busy or showing a dialog."
            )
        except Exception as e:
            return _errorResult(f"{type(e).__name__}: {e}")
        return toCallToolResult(text)

    async def onListResources(
        ctx    : Any,
        params : types.PaginatedRequestParams | None,
    ) -> types.ListResourcesResult:
        registry = bridge.driver().registry()
        infos = await onGui(lambda: listResources(registry))
        return types.ListResourcesResult(resources=[
            types.Resource(
                uri         = info.uri,
                name        = info.name,
                description = info.description,
                mime_type   = info.mime_type,
            )
            for info in infos
        ])

    async def onReadResource(
        ctx    : Any,
        params : types.ReadResourceRequestParams,
    ) -> types.ReadResourceResult:
        registry = bridge.driver().registry()
        uri = str(params.uri)
        mime_type, text = await onGui(lambda: readResource(registry, uri))
        return types.ReadResourceResult(contents=[
            types.TextResourceContents(uri=uri, mime_type=mime_type, text=text),
        ])

    async def onListPrompts(
        ctx    : Any,
        params : types.PaginatedRequestParams | None,
    ) -> types.ListPromptsResult:
        return types.ListPromptsResult(prompts=[
            types.Prompt(
                name        = PROMPT_NAME,
                title       = f"Editing {APP_NAME} diagrams",
                description = (
                    "Concepts and conventions for editing diagrams: items, "
                    "connectivity, naming and layout."
                ),
            ),
        ])

    async def onGetPrompt(
        ctx    : Any,
        params : types.GetPromptRequestParams,
    ) -> types.GetPromptResult:
        if params.name != PROMPT_NAME:
            raise ValueError(f"Unknown prompt: {params.name}")
        return types.GetPromptResult(messages=[
            types.PromptMessage(
                role    = "user",
                content = types.TextContent(type="text", text=promptText()),
            ),
        ])

    return Server(
        APP_NAME,
        instructions            = INSTRUCTIONS,
        on_list_tools           = onListTools,
        on_call_tool            = onCallTool,
        on_list_resources       = onListResources,
        on_read_resource        = onReadResource,
        on_list_prompts         = onListPrompts,
        on_get_prompt           = onGetPrompt,
        on_subscriptions_listen = changes.listen,
    )
