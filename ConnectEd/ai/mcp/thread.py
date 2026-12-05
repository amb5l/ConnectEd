"""The thread that serves MCP over Streamable HTTP on the loopback interface."""

from __future__ import annotations

import socket
import uvicorn

from typing import Self

from PyQt6.QtCore import QObject, QThread

from ...core.log import logger

from .auth   import BearerTokenMiddleware
from .bridge import GuiBridge
from .server import buildServer

HOST = "127.0.0.1"

_STOP_TIMEOUT_MS = 5000


class McpServerThread(QThread):
    """Create and start on the GUI thread. ``stop`` before the app exits."""

    _socket : socket.socket
    _server : uvicorn.Server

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
        app = buildServer(bridge).streamable_http_app(host=HOST)
        self._server = uvicorn.Server(uvicorn.Config(
            BearerTokenMiddleware(app, token),
            log_config                = None,
            access_log                = False,
            timeout_graceful_shutdown = 2,
        ))

    def port(self : Self) -> int:
        return int(self._socket.getsockname()[1])

    def run(self : Self) -> None:
        try:
            self._server.run(sockets=[self._socket])
        except Exception:
            logger.exception("MCP server stopped unexpectedly")

    def stop(self : Self) -> None:
        self._server.should_exit = True
        if not self.wait(_STOP_TIMEOUT_MS):
            logger.warning("MCP server thread did not stop in time")
