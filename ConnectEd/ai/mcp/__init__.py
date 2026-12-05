"""MCP server: exposes the AI diagram tools to MCP clients. See doc/AI_MCP.md.

Importing this package needs the optional ``mcp`` dependency. The rest of the
app must import it lazily, so that it starts without the SDK installed.

Inside this package ``import mcp`` still means the SDK, because imports are
absolute. Do not run a script from ``ConnectEd/ai/``: with that directory on
``sys.path``, this package would shadow the SDK.
"""

from __future__ import annotations

import json

from typing import Any, Self

from PyQt6.QtCore import QObject, QTimer

from ...core.check import checked

from ..driver import AiDriver

from .auth      import loadOrCreateToken, removeInstance, tokenPath, writeInstance
from .bridge    import GuiBridge
from .resources import listResources
from .thread    import HOST, McpServerThread

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...widgets.window import Window

SERVER_NAME = "connected"  # the name a client knows this server by

_STATUS_INTERVAL_MS = 1000
_MAX_LOGGED_ARGS    = 100  # characters of arguments in a Messages line


class McpService(QObject):
    """The running server and the objects it needs. Owned by ``Window``."""

    _window    : Window
    _token     : str
    _bridge    : GuiBridge
    _thread    : McpServerThread
    _timer     : QTimer
    _resources : list[tuple[str, str]]  # as last announced: URI and name

    @checked
    def __init__(self : Self, window : Window, port : int) -> None:
        """Starts serving. Raises ``OSError`` if the port cannot be bound."""
        super().__init__(window)
        self._window = window
        self._token  = loadOrCreateToken()
        # One driver, so one ref registry, shared by every client.
        self._bridge = GuiBridge(AiDriver(window), self, self._logCall)
        self._thread = McpServerThread(self._bridge, port, self._token, self)
        self._thread.start()
        writeInstance(self._thread.port())
        self._resources = self._resourceList()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._showStatus)
        self._timer.timeout.connect(self._watchResources)
        self._timer.start(_STATUS_INTERVAL_MS)
        self._showStatus()

    def url(self : Self) -> str:
        return f"http://{HOST}:{self._thread.port()}/mcp"

    def tokenPath(self : Self) -> str:
        return str(tokenPath())

    def clientConfig(self : Self) -> str:
        """What a client needs to connect, as the JSON most clients accept."""
        return json.dumps({
            "mcpServers" : {
                SERVER_NAME : {
                    "type"    : "http",
                    "url"     : self.url(),
                    "headers" : {"Authorization" : f"Bearer {self._token}"},
                },
            },
        }, indent=2)

    def stop(self : Self) -> None:
        self._timer.stop()
        self._thread.stop()
        removeInstance()
        self._window.statusBar().setMcp("")

    def _showStatus(self : Self) -> None:
        count = self._thread.clientCount()
        noun = "client" if count == 1 else "clients"
        self._window.statusBar().setMcp(
            f"MCP: {count} {noun}",
            f"MCP server on {self.url()}",
        )

    def _resourceList(self : Self) -> list[tuple[str, str]]:
        registry = self._bridge.driver().registry()
        return [(info.uri, info.name) for info in listResources(registry)]

    def _watchResources(self : Self) -> None:
        """Announce it when a document is opened, closed or renamed.

        The list is compared on the status timer because documents open
        and close in several places, with no one signal for all of them.
        """
        resources = self._resourceList()
        if resources != self._resources:
            self._resources = resources
            self._thread.resourcesChanged()

    def _logCall(self : Self, name : str, arguments : dict[str, Any], result : str) -> None:
        """One line in the Messages dock per tool call, so the user sees edits."""
        if (messages := self._window.messages()) is None:
            return
        args = json.dumps(arguments)
        if len(args) > _MAX_LOGGED_ARGS:
            args = args[:_MAX_LOGGED_ARGS] + "..."
        outcome = "ok"
        try:
            fields = json.loads(result)
            if isinstance(fields, dict) and fields.get("ok") is False:
                outcome = f"error: {fields.get('error')}"
        except ValueError:
            pass
        messages.appendPlainText(f"MCP: {name} {args} -> {outcome}")
