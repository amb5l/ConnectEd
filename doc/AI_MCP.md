# Plan: replace the in-app AI chat with an MCP server

Status: proposal, 2026-12-01.

## Goal

ConnectEd exposes its diagram tools through the **Model Context Protocol (MCP)**. The user drives ConnectEd from an MCP client they already use, such as Claude Desktop, Claude Code, VS Code or Cursor. ConnectEd stops shipping its own chat UI and LLM provider layer.

## Why

- **Less code to maintain.** The provider layer is about half of `ConnectEd/ai/` and has the most bugs ([REVIEW.md §5](REVIEW.md#5-ai-integration-connectedai)). Anthropic tool calls get empty arguments and the history is malformed. API keys are logged. Every vendor needs its own streaming and message-format code. With MCP, the client handles models, keys, streaming and the conversation.
- **Agents can do more.** A client agent also has the file system, a shell and other MCP servers. It can read a VHDL entity, build the matching block in ConnectEd, wire it up, and write the HDL back. That is the workflow the README describes, and ConnectEd does not need its own HDL import or export for it.
- **Most of the work already exists:**
  - `@aitool` tools take typed JSON-Schema arguments and are diagram-only.
  - `AiDriver.call` is the single place every tool call goes through.
  - `AiEditLock` lets only one agent write at a time.
  - `RefRegistry` hands out opaque object references.
  - Every edit already goes through the undoable scene API.

## Target architecture

```
MCP client (Claude Desktop / Claude Code / VS Code / ...)
   │  stdio                         │  Streamable HTTP
   ▼                                ▼
connected-mcp (stdio shim) ──HTTP──► MCP server thread (asyncio, in the ConnectEd process)
                                        │  queued Qt signal + concurrent.futures.Future
                                        ▼
                                     GuiBridge (QObject, GUI thread)
                                        │
                                     AiDriver.call → @aitool functions → undoable scene API
```

**The server runs inside the running app.** ConnectEd is a GUI app the user starts, so a client cannot launch it as a stdio subprocess. The server runs on a background thread with its own asyncio event loop. It serves Streamable HTTP on `127.0.0.1` only.

**The GUI thread runs every tool call.** Qt objects must only be touched from the GUI thread. The handler does this:
1. Creates a `concurrent.futures.Future`.
2. Emits a signal with `(name, arguments, future)`. The connection to `GuiBridge` is queued, so the slot runs on the GUI thread.
3. Awaits `asyncio.wrap_future(future)`.

The slot calls `AiDriver.call` and sets the future's result or exception. Tool code does not change.

**The stdio shim serves stdio-only clients.** `connected-mcp` is a console script and its own process. It reads the port and token of the running app from a per-user file and relays stdio messages over HTTP. If no app is running, it either reports that clearly or starts ConnectEd (see open questions). Clients that support HTTP connect directly.

**Package name.** Use `ConnectEd/mcp_server/`, not `ConnectEd/mcp/`. A directory named `mcp` can shadow the SDK package when a script is run from inside `ConnectEd/`.

## Phases

Each phase can be merged on its own. The in-app chat keeps working until Phase 5.

### Phase 0: make the tool layer safe to expose

These are REVIEW.md fixes that an external caller makes urgent.

- [ ] `callTool` returns `toolError(...)` for an unknown name instead of raising ([tools/utils.py:158](../ConnectEd/ai/tools/utils.py#L158)).
- [ ] `AiDriver.call` catches every exception. It logs the exception with a traceback and returns `{"ok": false, "error": ...}`. A malformed call can no longer abort the app.
- [ ] Check argument types before use in `block_pin.py` (`_edgeFromTool` and `_directionFromTool` call `.strip()` on unchecked values). The same applies to any other tool that trusts `parseToolArgs` too much. `parseToolArgs` currently skips (`continue`) some wrong types instead of rejecting them.
- [ ] Each write-tool call becomes one undo step. Wrap it in `beginMacro(f"AI: {name}")` / `endMacro()` inside `try/finally`. On failure, roll the macro back so a failed `add_block_pins` leaves nothing behind.
- [ ] Add a `QSettings` isolation fixture, so the new tests do not overwrite real preferences.

### Phase 1: an MCP server with the existing tools

- [ ] Add an optional dependency group `[project.optional-dependencies] mcp = ["mcp>=<tested version>"]`, using the official Python SDK, which brings starlette, uvicorn, anyio and pydantic. Pin the exact version in `requirements.txt` after testing. The app must start without it installed.
- [ ] Add `ConnectEd/mcp_server/`:
  - `bridge.py`: `GuiBridge(QObject)`, created on the GUI thread and owned by `Window`. It has a `requested(str, dict, object)` signal and a slot that runs `AiDriver.call`.
  - `server.py`: a low-level `mcp.server.Server`, not FastMCP decorators, because the tool list comes from `allToolSpecs()` at runtime:
    - `list_tools` maps each `ToolSpec` to an MCP `Tool` (name, description, `inputSchema = spec.parameters`).
    - `call_tool` goes through the bridge. It returns the JSON text as `TextContent` and sets `isError=True` when the result has `"ok": false`.
    - `ping` is dropped, because MCP has its own ping.
  - `thread.py`: a `QThread` that runs uvicorn with the Streamable HTTP app, plus clean shutdown from `Window.closeEvent`. That code already calls `ai.shutdown()`.
- [ ] **Security:**
  - Bind only to `127.0.0.1`.
  - Generate a random bearer token each time the app starts and reject requests without it.
  - Validate the `Origin` header to block DNS-rebinding attacks. The MCP spec requires this for local HTTP servers.
  - Write `{port, token, pid}` to a per-user file under `QStandardPaths.AppDataLocation` that only the user can read.
- [ ] **Settings:** `mcp/enabled` (default `false`) and `mcp/port` (default `0`, meaning the OS picks a free port). Both appear in the preferences UI, which also shows the address and a "Copy client config" button.
- [ ] **Edit lock:**
  - Widen `AiEditLock` so the holder can be any object. Its type is `AiChatSession` today.
  - Each MCP session takes the lock for the length of one write call. Write calls are already serialised on the GUI thread, so the lock only matters while the in-app chat still exists.
  - If the in-app chat holds the lock, the MCP call returns an error saying the diagram is busy.
- [ ] **RefRegistry:** keep one registry per server, shared by all sessions. References are `kind:N` handles that are dropped when their QObject is destroyed. That is enough for one local user.
- [ ] **Show activity in the app:**
  - A status-bar indicator shows `MCP: n clients`.
  - Each tool call writes one line to the Messages dock (tool name, short arguments, ok or error).
  - The user should see that an outside agent is editing.

**Done when** Claude Code can connect over HTTP (`claude mcp add --transport http connected http://127.0.0.1:<port>/mcp` plus the bearer header) and build a block with pins and connections. Ctrl+Z must undo each tool call in one step.

### Phase 2: the stdio shim and client setup

- [ ] Add the `connected-mcp` console script under `[project.scripts]`. It reads the port file and relays stdio to Streamable HTTP. If the app is not running, it returns a clear JSON-RPC error.
- [ ] Add `doc/MCP_CLIENTS.md` with copy-paste config for Claude Desktop, Claude Code, VS Code and Cursor.
- [ ] Add a "Copy client config" menu item that generates the JSON for the selected client.

### Phase 3: what the user is looking at

The in-app chat knows which window is active. An external agent must ask, so add these tools:

| Tool | Read or write | Purpose |
|---|---|---|
| `list_documents` | read | Open documents with their refs, types, file paths and whether they have unsaved changes |
| `get_active_document` | read | The active document's ref (extends `get_active_view`) |
| `get_selection` | read | Refs of the selected items in the active view |
| `select_items` | write (UI only) | Select and zoom to items, so the agent can show the user something |
| `open_document` / `save_document` | write | File operations, confirmed through elicitation (Phase 4) |

Add **resources**, which read-only clients can attach as context:
- `connected://doc/{ref}/xml`: the saved form of a diagram (from `xml.py`).
- `connected://doc/{ref}/netlist`: nets with their connected pins, as JSON.
- `connected://library/{name}/symbols`: the symbol interfaces.

Send `notifications/resources/list_changed` when a document is opened or closed.

Add **prompts**: publish `ai/prompt.md` as the prompt `connected_diagram_editing`. MCP clients do not apply a server's system prompt automatically. Keep the tool descriptions complete on their own and treat the prompt as optional.

### Phase 4: confirmation and safety

- [ ] **Make `ai/confirm_destructive` work** (today it is never read):
  - Mark tools that delete, overwrite or save to disk as `destructive=True` in `@aitool`.
  - Before running one, ask the user through MCP **elicitation** if the client supports it.
  - Otherwise, show a modal Qt confirmation dialog in ConnectEd.
- [ ] **Tool annotations:** set `readOnlyHint`, `destructiveHint` and `idempotentHint` so clients can choose their own approval behaviour.
- [ ] **Rate and size limits:** cap the arguments and the number of items per call (for example `add_block_pins`) so a runaway agent cannot freeze the GUI thread.

### Phase 5: retire the in-app chat

Make this decision only after Phases 1 to 3 have been used for real work.

- [ ] Remove these files:
  - from `ConnectEd/ai/`: `providers/`, `chat_worker.py`, `session.py`, `profiles.py`, `profile_models.py`, `profile_refresh.py`, `welcome.py`, `chat_mru.py`, `html.py`
  - `widgets/window/ai/chat/`
  - `widgets/dialogs/ai_profiles.py`
- [ ] Remove the matching `ai/*` settings keys, with a migration that deletes them from QSettings, and the profile-related menu entries.
- [ ] Remove `openai` and `anthropic` from the dependencies.
- [ ] Move the survivors (`tools/`, `refs.py`, `lock.py`, `driver.py`, `types.py`, `prompt.md`) into `ConnectEd/mcp_server/`, or leave `ai/` as the tool package. Simplify `AiEditLock` if a single writer is guaranteed.
- [ ] Remove the related tests: about 15 of the 23 files in `tests/unit/ai/` cover the chat, profiles and providers. Keep the tool, ref, lock and driver tests.

There is a middle option. If an in-app prompt box still seems worth having, it can become a **thin MCP client** of the app's own server. It would talk to a single provider, or embed the Claude Agent SDK. That keeps one tool surface, but it is a separate project, so don't start it until users ask for it.

## Testing

**Unit tests:**
- `GuiBridge`: a call from a worker thread runs on the GUI thread, and the result or exception reaches the future.
- `list_tools` matches `allToolSpecs()`, and every schema is valid JSON Schema.
- An `ok: false` result becomes `isError`. An unknown tool returns an error and does not raise.
- Undo: one tool call is one undo step, and a failed batch leaves the undo stack and the scene unchanged.

**In-process protocol tests:** use the SDK's in-memory client/server connection to call each tool against a fixture diagram, without HTTP.

**Integration test:** start the app with `--nosplash` and `mcp/enabled`, connect over HTTP with the token, and run the "build a block, add pins, connect" scenario. Also check:
- A request with a missing token or a foreign `Origin` is rejected.
- `connected-mcp` relays correctly.

**Manual check:** run the Phase 1 "done when" scenario in Claude Code and in Claude Desktop through the shim.

## Risks

| Risk | Mitigation |
|---|---|
| A long tool call blocks the GUI | Keep tools small and bounded (Phase 4 limits). Put a timeout on the bridge future and report the timeout to the client. |
| Agent edits surprise the user | One undo step per call, the activity log and status indicator, and confirmation for destructive tools |
| A local process abuses the port | Bind to `127.0.0.1`, require a bearer token, validate `Origin`, and make the token file readable only by the user. The server is off by default. |
| The MCP spec and SDK change | Use the official SDK and pin it. Keep all protocol code in `mcp_server/server.py`, separate from tool code. |
| Users without an MCP client lose AI features | Phase 5 is a separate decision and needs a release note. Until then, the in-app chat keeps working. |
| Refs go stale across document reloads | References are already dropped when their QObject is destroyed. Return a clear "stale ref" error, as `get_sheet` already does in its tests. |

## Open questions

1. When the app isn't running, should the shim start it, or only report that? Starting it is friendlier but makes a second instance and window ownership harder.
2. Should several MCP clients be able to connect at once? The design allows it, but it may be better to allow one writing client.
3. Should `scripting/` be exposed? I recommend not: arbitrary Python in the GUI process is a much larger trust boundary than typed tools. Typed tools for each scripting capability can be added as they are needed.
4. Should the agent be able to read and write HDL files through ConnectEd, or leave that to the client's own file tools? The second keeps ConnectEd smaller and is the recommended default.
