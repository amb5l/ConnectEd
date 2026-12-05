"""The thread that serves MCP over Streamable HTTP on the loopback interface."""

from __future__ import annotations

import socket
import uvicorn

from typing import Any, Self

from PyQt6.QtCore import QObject, QThread

from ...core.log import logger

from .auth    import BearerTokenMiddleware
from .bridge  import GuiBridge
from .changes import ResourceChanges
from .server  import buildServer

HOST = "127.0.0.1"

_STOP_TIMEOUT_MS = 5000


class McpServerThread(QThread):
    """Create and start on the GUI thread. ``stop`` before the app exits."""

    _socket  : socket.socket
    _changes : ResourceChanges
    _mcp     : Any
    _server  : uvicorn.Server

    def __init__(
        self   : Self,
        bridge : GuiBridge,
        port   : int,
        token  : str,
        parent : QObject | None = None,
    ) -> None:
        """Binds the port here, so a port in use raises ``OSError`` to the caller."""
        super().__init__(parent)
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._socket.bind((HOST, port))
        except OSError:
            self._socket.close()
            raise
        # The SDK checks Host and Origin for a loopback host (DNS rebinding).
        self._changes = ResourceChanges()
        self._mcp = buildServer(bridge, changes=self._changes)
        app = self._mcp.streamable_http_app(host=HOST)
        self._server = uvicorn.Server(uvicorn.Config(
            BearerTokenMiddleware(app, token),
            log_config                = None,
            access_log                = False,
            timeout_graceful_shutdown = 2,
        ))

    def port(self : Self) -> int:
        return int(self._socket.getsockname()[1])

    def clientCount(self : Self) -> int:
        """How many client sessions are open. Safe to call from any thread."""
        # The SDK has no public count; its session table is the only source.
        sessions = getattr(self._mcp.session_manager, "_server_instances", {})
        return len(sessions)

    def resourcesChanged(self : Self) -> None:
        """Tell listening clients to list the resources again. Any thread."""
        self._changes.announce()

    def run(self : Self) -> None:
        try:
            self._server.run(sockets=[self._socket])
        except Exception:
            logger.exception("MCP server stopped unexpectedly")

    def stop(self : Self) -> None:
        self._server.should_exit = True
        if not self.wait(_STOP_TIMEOUT_MS):
            logger.warning("MCP server thread did not stop in time")
