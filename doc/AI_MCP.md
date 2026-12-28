# Plan: replace the in-app AI chat with an MCP server

Status: in progress. Proposed 2026-12-01. The first part of Phase 1a works (see [Phase 1a](#phase-1a-claude-code-drives-a-development-instance)). Revised 2026-12-05: a development-first slice comes first (Phase 1a), the in-app chat is retired as part of this work (Phase 5), and the open questions have recommended answers.

## Goal

ConnectEd exposes its diagram tools through the **Model Context Protocol (MCP)**. The user drives ConnectEd from an MCP client they already use, such as Claude Desktop, Claude Code, VS Code or Cursor. ConnectEd stops shipping its own chat UI and LLM provider layer.

**The first milestone is narrower.** Claude Code drives a development instance of ConnectEd: it edits diagrams, and uses that to test changes to the codebase. This decides the order of work. A coding agent restarts the app often and must see what its edits did, so a stable connection and tools for observing the app come before the preferences UI, the stdio shim and confirmation prompts.

MCP does not replace `scripting/`. Scripted pytest runs remain the way to write regression tests. MCP adds a live session that an agent can explore step by step.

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

**Nothing persistent runs outside the app.** There is no separate server or broker process for ConnectEd to register with. The server exists only while ConnectEd runs, because every tool call needs the GUI thread of a live app.

**The address stays the same across restarts.** A client that connects over HTTP stores the URL and token in its own configuration, so both must survive an app restart:
- The port is fixed. It comes from `mcp/port`, and `--mcp-port` overrides it for one launch. If the port is taken, the server does not start and the app says why.
- The token is generated once and kept in a file that only the user can read. It is not regenerated at each start.

**The stdio shim serves stdio-only clients.** `connected-mcp` is a console script that the MCP client starts as a subprocess. It lives as long as the client session and holds no state. It reads the port and token of the running app from a per-user file and relays stdio messages over HTTP. It keeps running while the app restarts and connects to the new instance on the next call. If no app is running, it reports that clearly; it never starts ConnectEd. Clients that support HTTP connect directly and do not need it.

**Package location.** The server is the package `ConnectEd/ai/mcp/`, so that everything AI-related lives under `ConnectEd/ai/`. Inside it, `import mcp` still means the SDK, because imports are absolute. A directory named `mcp` would shadow the SDK only for a script run from inside `ConnectEd/ai/`, and no script is run from there. It must not sit directly in `ConnectEd/`, where `main.py` is.

## Status (2026-12-05)

The server and the full set of diagram editing tools are built and tested. The in-app chat has been removed (Phase 5 is complete). The release note is in [RELEASE_NOTES.md](RELEASE_NOTES.md).

**What works**

- The server runs inside the app. Turn it on with `--mcp`, with the setting `mcp/enabled`, or with **AI > MCP Server**. **AI > Copy MCP Client Config** puts the client configuration on the clipboard. Client setup is in [MCP_CLIENTS.md](MCP_CLIENTS.md).
- 39 tools for any client, and 7 more with `--dev`:

  | Group | Tools |
  |---|---|
  | Look | `get_active_view`, `get_sheet`, `get_items`, `get_item_details`, `get_wires`, `get_netlist`, `get_selection`, `list_documents` |
  | Place | `add_block`, `add_block_pin`, `add_block_pins`, `add_port`, `add_gate`, `add_net_label`, `add_tap`, `add_text`, `add_line`, `add_rectangle`, `add_ellipse`, `add_polyline`, `add_wire`, `add_connection` |
  | Edit | `set_properties`, `delete_properties`, `move_items`, `rotate_items`, `delete_items`, `duplicate_items`, `copy_items`, `cut_items`, `paste_items`, `select_items`, `undo`, `redo` |
  | Documents | `new_document`, `open_document`, `save_document`, `close_document`, `activate_view` |
  | Developer (`--dev`) | `screenshot`, `get_errors`, `quit`, `list_actions`, `invoke_action`, `get_dialog`, `cancel_dialog` |

- Resources: `connected://doc/{n}/xml` and `connected://doc/{n}/netlist` for each open document. Prompt: `connected_diagram_editing`.
- A client that listens (`subscriptions/listen`, protocol 2026-07-28 and later) is told when a document is opened, closed or renamed, so it can list the resources again.
- The instructions sent at connect carry the main conventions (grid, port placement, bus suffixes, checking the netlist), because most clients never fetch the prompt. The app and `connected-mcp` send the same text ([instructions.py](../ConnectEd/ai/mcp/instructions.py)).
- `readOnlyHint` is false for a tool that edits a document and for a tool that changes what the user sees (`select_items`, `activate_view`, `screenshot`).
- The stdio shim `connected-mcp`, for clients that cannot use HTTP. It finds the app through `mcp-server.json` and connects for each request, so it survives an app restart. If the app is closed it still lists the tools (from a saved copy) and answers calls with a message that says how to start the app.
- Every call is checked before the tool runs: unknown argument names, wrong types, values outside an enum, arrays over 1000 items and strings over 100,000 characters are errors.
- Each write call is one undo step.
- Refs are stable: an object keeps the same `kind:N` ref for as long as it lives.
- Each call is logged in the Messages dock, and the status bar shows `MCP: n clients`.
- Every result reports exceptions the call left behind (`uncaught_errors`) and the title of any modal dialog that is open (`modal_dialog`).

**Rules that protect the user**

- `save_document` over a different existing file, or over a file with parts that could not be read, and `close_document` with `discard`, ask the user in a dialog first. Developer mode and `mcp/confirm_destructive = false` skip the question.
- While that question is open, every tool call is refused. The answer must be the user's.
- An agent can read a dialog (`get_dialog`) and cancel it (`cancel_dialog`). It cannot press any other button.

**Not done**

- A preferences page for the server (the menu items and settings exist), and a way to regenerate the token.
- The `connected://library/{name}/symbols` resource.
- Resource change notices for a client on a protocol version before 2026-07-28, and for any client of `connected-mcp` (it connects to the app for each request, so it has no stream to pass notices along). Such a client must list the resources again itself.
- There is no `edit_block_pin` tool. The one inherited from the chat added a second pin instead of editing. A pin is changed with `set_properties` (Name, Dir, Edge, Offset).
- Confirmation through MCP elicitation. The Qt dialog is used for every client.
- `idempotentHint` annotations. `readOnlyHint` and `destructiveHint` are set.
- A pinned SDK version in `requirements.txt`.
- The shim imports the `ConnectEd.ai` package, which is heavier than it needs to be.

**App bugs this work found and fixed**

Driving the app through the tools showed three faults that have nothing to do with MCP:

1. A net label did not name its net when it was added, deleted, or restored by undo. It did so only when moved or edited. Fixed in `CmdAddRemoveMixin` ([cmd/__init__.py](../ConnectEd/widgets/graphics/scenes/diagram/cmd/__init__.py)).
2. A diagram that held a tap could not be saved (`val2str` did not know `TapHandleId`) or loaded (`Tap` was missing from the element table). Fixed in [core/utils.py](../ConnectEd/core/utils.py) and [scenes/diagram/xml.py](../ConnectEd/widgets/graphics/scenes/diagram/xml.py).
3. A wire to the bus side of a tap raised "Bad tap minor node": the netlist tested for the wrong node class. Fixed in [netlist.py](../ConnectEd/widgets/graphics/scenes/diagram/netlist.py). The tapped wire now joins the bus's net, but its own suffix (such as `[3]`) is not shown on the subnet; that may need more work.

## Phases

Each phase can be merged on its own. The phase numbers are kept because REVIEW.md refers to them, but they are not the order of work.

The order of work is:
1. The first item of Phase 0.
2. Phase 1a.
3. Phase 5, the retirement of the in-app chat. It comes early because it is decided, and because it removes code that the later phases would otherwise have to work around.
4. The editing tools of Phase 3.
5. The rest, as needed.

The in-app chat keeps working until Phase 5. Between Phase 1a and Phase 5 the two exist side by side: if a chat holds the edit lock, an MCP write call fails with the existing "edit lock" error. That is acceptable for the short time it lasts.

### Phase 0: make the tool layer safe to expose

These are REVIEW.md fixes that an external caller makes urgent. Only the `AiDriver.call` item blocks Phase 1a. The rest can follow it.

State on 2026-12-05:
- `sys.excepthook` is installed (`core/excepthook.py`), so an exception in a Qt callback no longer aborts the app. The bridge slot still needs its own catch-all: without one, the future is never completed and the client waits until the timeout.
- `core/undo.py` has `undoMacro`, which rolls back on failure. Only `add_connection` uses it so far.
- Settings can be isolated by setting `CONNECTED_SETTINGS_DIR`.

- [x] `callTool` returns `toolError(...)` for an unknown name instead of raising ([tools/utils.py:158](../ConnectEd/ai/tools/utils.py#L158)).
- [x] `AiDriver.call` catches every exception. It logs the exception with a traceback and returns `{"ok": false, "error": ...}`. A malformed call can no longer abort the app.
- [x] Check argument types before use in `block_pin.py` (`_edgeFromTool` and `_directionFromTool` call `.strip()` on unchecked values). The same applies to any other tool that trusts `parseToolArgs` too much. `parseToolArgs` currently skips (`continue`) some wrong types instead of rejecting them. Done: `parseToolArgs` now rejects wrong types and unknown names, and the pin fields inside `add_block_pins` are checked.
- [x] Each write-tool call becomes one undo step. Wrap it in `undoMacro(stack, f"AI: {name}")`, which rolls back on failure, so a failed `add_block_pins` leaves nothing behind. Done inside each tool that makes more than one change, rather than in one wrapper.
- [x] Make sure the new tests set `CONNECTED_SETTINGS_DIR`, so they do not overwrite real preferences. `tests/conftest.py` does this for every test.

### Phase 1a: Claude Code drives a development instance

This is the smallest slice that meets the first milestone. It has no preferences UI, no status indicator, no shim and no change to the edit lock.

**State on 2026-12-05.** A client can create a new diagram, place text at its centre, take a screenshot, and undo and redo the edit, all over HTTP with the token. The items ticked below are done. Three things are still missing from this phase: `get_netlist`, `invoke_action` with its modal-dialog rule, and an integration test that starts the app and connects over HTTP.

- [x] Confirm that the `mcp` SDK and its dependencies (pydantic in particular) install on the project's Python 3.14 environment. Version 2.3.0 installs and works. Its API differs from version 1: handlers are passed to the `Server` constructor as `on_list_tools` and `on_call_tool`, and the types live in the `mcp_types` package.
- [x] Build the dependency group and `ConnectEd/ai/mcp/`: `auth.py` (token and its middleware), `bridge.py`, `server.py`, `thread.py`, and `McpService` in `__init__.py`, which `Window` owns.
- [x] **Launch flags** in `core/args.py`:
  - `--mcp` starts the server for this launch. There is no `mcp/enabled` setting yet.
  - `--mcp-port N` sets the port. The default is 8427, which is provisional. A test instance uses the flag to avoid the port of an instance the user has open.
- [x] **Security:** loopback only, the persistent bearer token, and the `Origin` and `Host` checks. The SDK does those checks itself when the host is `127.0.0.1`. The token is in the file `mcp-token`, in `CONNECTED_SETTINGS_DIR` if that is set and otherwise in the user's application data directory.
- [x] **Developer tools.** These are registered only when the app runs with `--dev`. They never appear in the preferences UI.

  | Tool | Purpose | Done |
  |---|---|---|
  | `screenshot` | An image of a view or of the whole window, returned as MCP image content. It can zoom to the sheet or to one item first. | yes |
  | `undo` / `redo` | Step a diagram's undo stack | yes |
  | `get_errors` | Exceptions caught by the except hook since they were last reported (`takeUncaughtErrors`) | yes |
  | `new_document` | Create and open an empty document (brought forward from Phase 3) | yes |
  | `quit` | Close the app, so the agent can restart it after a code change. It is a developer tool because developer mode discards unsaved changes without asking; otherwise the "save changes?" dialog would leave the app open and the agent waiting. | yes |
  | `get_netlist` | Nets with their connected pins, as JSON. Now a normal tool. | yes |
  | `invoke_action` | Trigger a menu action by name. `list_actions` lists the names. | yes |

- [x] **Report errors with every result.** If a tool call leaves uncaught exceptions behind, the bridge adds them to that call's result as `uncaught_errors`. An agent testing a change then sees a failure at the call that caused it.
- [x] **Timeout.** A call that takes longer than 30 s on the GUI thread returns an error to the client.
- [x] **Modal dialogs.** An action that opens a modal dialog blocks the GUI-thread slot, so the call would never return. In this phase `invoke_action` returns an error if a modal dialog is open when the action finishes or the bridge timeout expires, and names the dialog. Tools to inspect and answer a dialog can follow if they are needed. Done differently: `invoke_action` returns at once and triggers the action afterwards, every result names an open dialog in `modal_dialog`, and `get_dialog` and `cancel_dialog` inspect and cancel it.

**How the agent runs it.** The agent starts the app itself from the shell, so that it controls the code, the flags and the settings:

```
CONNECTED_SETTINGS_DIR=<dir> python -m ConnectEd.main --nosplash --dev --mcp --mcp-port <port>
```

Use the same settings directory each time, so that the token in `<dir>/mcp-token` stays the same.

The server is registered with Claude Code once, at local scope, because the entry holds the token:

```
claude mcp add --transport http connected http://127.0.0.1:<port>/mcp --header "Authorization: Bearer <token>"
```

After an app restart, Claude Code may need a manual reconnect. If that becomes a nuisance, build the shim (Phase 2) next, because it survives restarts.

**Done when** Claude Code can start a development instance, build a block with pins and connections, take a screenshot of the result, undo each tool call in one step, and read back any exception the edits raised.

### Phase 1b: finish the server for end users

- [ ] Add an optional dependency group `[project.optional-dependencies] mcp = ["mcp>=<tested version>"]`, using the official Python SDK, which brings starlette, uvicorn, anyio and pydantic. Pin the exact version in `requirements.txt` after testing. The app must start without it installed. Done except for the pin in `requirements.txt`.
- [x] Add `ConnectEd/ai/mcp/`:
  - `bridge.py`: `GuiBridge(QObject)`, created on the GUI thread and owned by `Window`. It has a `requested(str, dict, object)` signal and a slot that runs `AiDriver.call`.
  - `server.py`: a low-level `mcp.server.Server`, not FastMCP decorators, because the tool list comes from `allToolSpecs()` at runtime:
    - `list_tools` maps each `ToolSpec` to an MCP `Tool` (name, description, `inputSchema = spec.parameters`).
    - `call_tool` goes through the bridge. It returns the JSON text as `TextContent` and sets `isError=True` when the result has `"ok": false`.
    - `ping` is dropped, because MCP has its own ping.
  - `thread.py`: a `QThread` that runs uvicorn with the Streamable HTTP app, plus clean shutdown from `Window.closeEvent`. That code already calls `ai.shutdown()`.
- [x] **Security:** (done, except that the token cannot be regenerated from the UI, and there is one instance file, `mcp-server.json`, not one per instance)
  - Bind only to `127.0.0.1`.
  - Generate a random bearer token once, store it in a file under `QStandardPaths.AppDataLocation` that only the user can read, and reject requests without it. The preferences UI can regenerate it.
  - Validate the `Origin` header to block DNS-rebinding attacks. The MCP spec requires this for local HTTP servers.
  - Write `{port, pid}` to one file per running instance in the same directory, and remove it on exit. The shim uses these files to find the app, and checks the pid to ignore a file left by a crash.
- [ ] **Settings:** `mcp/enabled` (default `false`) and `mcp/port` (a fixed default, to be chosen). Both appear in the preferences UI, which also shows the address and a "Copy client config" button. Done as settings and two items in the AI menu. There is no preferences page yet.
- [x] **Clients:** several clients may connect at once. Calls are serialised on the GUI thread, so no further locking is needed between them.
- [x] **Edit lock:** nothing to do. `AiEditLock` only keeps chat sessions apart, and Phase 5 removes it together with the chat.
- [x] **RefRegistry:** keep one registry per server, shared by all sessions. References are `kind:N` handles that are dropped when their QObject is destroyed. That is enough for one local user. An object also keeps the same ref from call to call.
- [x] **Show activity in the app:**
  - A status-bar indicator shows `MCP: n clients`.
  - Each tool call writes one line to the Messages dock (tool name, short arguments, ok or error).
  - The user should see that an outside agent is editing.

**Done when** a user can enable the server in preferences, copy the client configuration, and see each call from a connected client in the Messages dock.

### Phase 2: the stdio shim and client setup

Build this when a stdio-only client such as Claude Desktop is wanted, or earlier if reconnecting after each restart gets in the way of Phase 1a.

- [x] Add the `connected-mcp` console script under `[project.scripts]`. It reads the port file and relays stdio to Streamable HTTP. If the app is not running, it returns a clear JSON-RPC error. It connects for each request, so it needs no pid check: a stale file just fails to connect.
- [x] Add `doc/MCP_CLIENTS.md` with copy-paste config for Claude Desktop, Claude Code, VS Code and Cursor.
- [x] Add a "Copy client config" menu item that generates the JSON for the selected client. It copies the HTTP form, which most clients accept.

### Phase 3: more tools, and what the user is looking at

**Editing tools come first.** (All of the tools below are now built; see Status.) When this plan was written there were eight tools: `add_block`, `add_block_pin`, `add_block_pins`, `edit_block_pin`, `add_connection`, `get_active_view`, `get_sheet` and `get_items`. An agent cannot delete, move or select anything, or create, open or save a document. Until it can, it cannot reproduce most editing bugs. Add these straight after Phase 1a, in this order:

`add_text` is already there: it places a line of text, with a choice of which point of the text sits at the given position. `new_document` exists as a developer tool.

1. `delete_items` and `move_items`
2. `select_items` and `get_selection`. `select_items` also zooms to the items, so the agent can show the user something.
3. `new_document`, `open_document` and `save_document`. These are normal tools, because confirmation is in place.
4. `cut`, `copy` and `paste`

**Then the tools for working alongside a user.** The in-app chat knows which window is active. An external agent must ask, so add these tools:

| Tool | Read or write | Purpose |
|---|---|---|
| `list_documents` | read | Open documents with their refs, types, file paths and whether they have unsaved changes |
| `get_active_document` | read | The active document's ref (extends `get_active_view`) |

Add **resources**, which read-only clients can attach as context:
- `connected://doc/{ref}/xml`: the saved form of a diagram (from `xml.py`).
- `connected://doc/{ref}/netlist`: nets with their connected pins, as JSON.
- `connected://library/{name}/symbols`: the symbol interfaces.

Send `notifications/resources/list_changed` when a document is opened or closed.

Add **prompts**: publish `ai/prompt.md` as the prompt `connected_diagram_editing`. MCP clients do not apply a server's system prompt automatically. Keep the tool descriptions complete on their own and treat the prompt as optional.

### Phase 4: confirmation and safety

- [ ] **Make `ai/confirm_destructive` work** (today it is never read): Done with the Qt dialog only; elicitation is not used.
  - Mark tools that delete, overwrite or save to disk as `destructive=True` in `@aitool`.
  - Before running one, ask the user through MCP **elicitation** if the client supports it.
  - Otherwise, show a modal Qt confirmation dialog in ConnectEd.
- [ ] **Tool annotations:** set `readOnlyHint`, `destructiveHint` and `idempotentHint` so clients can choose their own approval behaviour. `readOnlyHint` and `destructiveHint` are set; `idempotentHint` is not.
- [x] **Rate and size limits:** cap the arguments and the number of items per call (for example `add_block_pins`) so a runaway agent cannot freeze the GUI thread.

### Phase 5: retire the in-app chat

This is decided: the chat is retired as part of this work. Do it as soon as Phase 1a meets its "done when", so that the replacement is proven before the chat goes. Do not fix the chat and provider bugs in REVIEW.md §5.2 in the meantime, unless one blocks other work.

- [x] Remove these files: Also `prompt.py` and `widgets/window/ai/manager.py`.
  - from `ConnectEd/ai/`: `providers/`, `chat_worker.py`, `session.py`, `profiles.py`, `profile_models.py`, `profile_refresh.py`, `welcome.py`, `chat_mru.py`, `html.py`
  - `widgets/window/ai/chat/`
  - `widgets/dialogs/ai_profiles.py`
- [x] Remove the matching `ai/*` settings keys, with a migration that deletes them from QSettings, and the profile-related menu entries. `Settings.load` deletes the stored `ai` group, and `ai/confirm_destructive` became `mcp/confirm_destructive`.
- [x] Remove `openai` and `anthropic` from the dependencies.
- [x] Remove `lock.py`. Calls are serialised on the GUI thread, so nothing needs the lock once the chat is gone. `AiDriver.call` loses its `session` argument and its lock check.
- [x] Leave the survivors (`tools/`, `refs.py`, `driver.py`, `types.py`, `prompt.md`) in `ConnectEd/ai/` as the tool package. Nothing in them depends on MCP.
- [x] Remove the `import ConnectEd.ai.providers` step from start-up in `main.py`.
- [x] Write a release note: AI features now need an MCP client. See [RELEASE_NOTES.md](RELEASE_NOTES.md).
- [x] Remove the related tests: about 15 of the 23 files in `tests/unit/ai/` cover the chat, profiles and providers. Keep the tool, ref and driver tests.

An in-app prompt box can come back later if users ask for one. It would be a **thin MCP client** of the app's own server. It would talk to a single provider, or embed the Claude Agent SDK. That keeps one tool surface, but it is a separate project.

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

**Manual check:** run the Phase 1a "done when" scenario in Claude Code. Once Phase 2 is built, run it in Claude Desktop through the shim.

## Risks

| Risk | Mitigation |
|---|---|
| A long tool call blocks the GUI | Keep tools small and bounded (Phase 4 limits). Put a timeout on the bridge future and report the timeout to the client. |
| Agent edits surprise the user | One undo step per call, the activity log and status indicator, and confirmation for destructive tools |
| A local process abuses the port | Bind to `127.0.0.1`, require a bearer token, validate `Origin`, and make the token file readable only by the user. The server is off by default. |
| The MCP spec and SDK change | Use the official SDK and pin it. Keep all protocol code in `ai/mcp/server.py`, separate from tool code. |
| Users without an MCP client lose AI features | Accepted. Phase 5 includes a release note. Phase 2 and `doc/MCP_CLIENTS.md` make it easy to set up a client. |
| Refs go stale across document reloads | References are already dropped when their QObject is destroyed. Return a clear "stale ref" error, as `get_sheet` already does in its tests. |

## Recommended answers to the open questions

These are recommendations from the 2026-12-05 review. They are not yet agreed.

1. **When the app isn't running, should the shim start it?** No. The shim only reports that the app is not running. An agent that tests code changes must start the app itself to control the code, the flags and the settings. Starting it from the shim also raises the problems of a second instance and of window ownership.
2. **Should several MCP clients be able to connect at once?** Yes. Calls are serialised on the GUI thread, and that is enough for one local user. `AiEditLock` is not extended to MCP; Phase 5 removes it.
3. **Should `scripting/` be exposed?** No. Arbitrary Python in the GUI process is a much larger trust boundary than typed tools, and an agent with a shell can already run scripted tests. Phase 1a adds typed developer tools behind `--dev` instead.
4. **Should the agent read and write HDL files through ConnectEd?** No. Leave that to the client's own file tools, which keeps ConnectEd smaller.

## Still open

1. Which fixed port is the default for `mcp/port`? The code uses 8427 for now.
2. Should an agent ever be able to answer a dialog, not just cancel it? Today it can read and cancel one. Answering is deliberately left out, so that an agent cannot approve its own destructive action.
3. Should `invoke_action` stay a developer tool for good, or become a normal tool once Phase 4 can confirm destructive actions?
