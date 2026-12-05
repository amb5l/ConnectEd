# Connecting an AI client to ConnectEd

ConnectEd can let an AI client, such as Claude Code or Claude Desktop, read and edit your diagrams. It does this through MCP (the Model Context Protocol). This page shows how to turn that on and how to set up each client.

## 1. Install the MCP support

The MCP support is optional. Install it into the same Python environment as ConnectEd:

```
pip install -e ".[mcp]"
```

ConnectEd starts normally without it; only the MCP server is unavailable.

## 2. Turn the server on

Do one of these:

- In ConnectEd, choose **AI > MCP Server**. The choice is remembered.
- Start ConnectEd with `--mcp`:

  ```
  python -m ConnectEd.main --mcp
  ```

The status bar then shows `MCP: 0 clients`. The server listens on `http://127.0.0.1:8427/mcp`. To use another port, start with `--mcp-port <port>` or change the setting `mcp/port`.

The server accepts connections from your own computer only, and only from a client that sends your token. ConnectEd creates the token the first time the server starts and keeps it in the file `mcp-token` in your application data directory. Treat the token like a password: any program that has it can edit your open diagrams.

## 3. Set up your client

There are two ways to connect. Use the first if your client supports it.

| Way | How it works | Use it when |
|---|---|---|
| HTTP | The client connects straight to ConnectEd | The client supports HTTP servers with a header (Claude Code, VS Code, Cursor) |
| `connected-mcp` | A small program the client starts, which passes requests on to ConnectEd | The client only starts local programs (Claude Desktop), or you restart ConnectEd often |

For HTTP, choose **AI > Copy MCP Client Config** in ConnectEd. This puts the configuration, with your address and token, on the clipboard. It looks like this:

```json
{
  "mcpServers": {
    "connected": {
      "type": "http",
      "url": "http://127.0.0.1:8427/mcp",
      "headers": {"Authorization": "Bearer <your token>"}
    }
  }
}
```

`connected-mcp` needs no token in the client's configuration. It reads the token and the port from ConnectEd's own files.

### Claude Code

Over HTTP, at local scope, so that the token stays out of any shared project file:

```
claude mcp add --transport http connected http://127.0.0.1:8427/mcp --header "Authorization: Bearer <your token>"
```

Or through `connected-mcp`, which keeps working when ConnectEd restarts:

```
claude mcp add connected -- connected-mcp
```

Check the connection with `/mcp` inside Claude Code.

### Claude Desktop

Open **Settings > Developer > Edit Config** and add:

```json
{
  "mcpServers": {
    "connected": {
      "command": "connected-mcp"
    }
  }
}
```

If Claude Desktop cannot find `connected-mcp`, give the full path to it. It is in the `Scripts` folder (Windows) or `bin` folder (macOS, Linux) of the Python environment where you installed ConnectEd. Restart Claude Desktop after you change the file.

### VS Code

Add this to `.vscode/mcp.json` in your workspace, or to your user configuration with the command **MCP: Open User Configuration**:

```json
{
  "servers": {
    "connected": {
      "type": "http",
      "url": "http://127.0.0.1:8427/mcp",
      "headers": {"Authorization": "Bearer <your token>"}
    }
  }
}
```

Do not commit a file that holds your token. To keep the token out of the file, use `connected-mcp` instead:

```json
{
  "servers": {
    "connected": {"type": "stdio", "command": "connected-mcp"}
  }
}
```

### Cursor

Add this to `~/.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "connected": {
      "url": "http://127.0.0.1:8427/mcp",
      "headers": {"Authorization": "Bearer <your token>"}
    }
  }
}
```

## What the client can do

The client can look at your open diagrams, place and wire items, change properties, move, rotate, copy and delete items, and create, open, save and close documents. Every edit is one step in the diagram's undo history, so you can undo anything the client did with **Edit > Undo**.

You can see what a client is doing:

- The status bar shows how many clients are connected.
- The Messages dock shows one line for each request.

ConnectEd asks you before a client does something that cannot be undone:

- saving over a different file that already exists
- closing a document and discarding its unsaved changes

While that question is on screen, the client can do nothing else. To turn the question off, set `mcp/confirm_destructive` to false.

## If it does not work

| What you see | What to do |
|---|---|
| "ConnectEd is not running, or its MCP server is off" | Start ConnectEd and choose **AI > MCP Server**. |
| The client reports 401 or "unauthorized" | The token in the client's configuration is wrong. Copy the configuration again from **AI > Copy MCP Client Config**. |
| The Messages dock says "MCP server not started on port ..." | Another program is using the port. Choose another with `--mcp-port` or `mcp/port`, then update the client's configuration. `connected-mcp` finds the new port by itself. |
| The Messages dock says "MCP server not started ... Install the 'mcp' extra" | Do step 1. |
| The client connected before but not after a restart of ConnectEd | Reconnect in the client, or use `connected-mcp`, which reconnects for every request. |

## For developers

Start ConnectEd with `--dev` as well to add tools for testing the app itself: screenshots, reading uncaught exceptions, triggering menu actions, reading and cancelling dialogs, and quitting. In developer mode ConnectEd does not ask before destructive actions, so use it with a separate settings directory:

```
CONNECTED_SETTINGS_DIR=<dir> python -m ConnectEd.main --nosplash --dev --mcp --mcp-port <port>
```

The design is described in [AI_MCP.md](AI_MCP.md).
