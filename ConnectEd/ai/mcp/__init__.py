"""MCP server: exposes the AI diagram tools to MCP clients. See doc/AI_MCP.md.

Importing this package needs the optional ``mcp`` dependency. The rest of the
app must import it lazily, so that it starts without the SDK installed.

Inside this package ``import mcp`` still means the SDK, because imports are
absolute. Do not run a script from ``ConnectEd/ai/``: with that directory on
``sys.path``, this package would shadow the SDK.
"""

from __future__ import annotations

from typing import Self

from ...core.check import checked

from ..driver import AiDriver

from .auth   import loadOrCreateToken, tokenPath
from .bridge import GuiBridge
from .thread import HOST, McpServerThread

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...widgets.window import Window

DEFAULT_PORT = 8427


class McpService:
    """The running server and the objects it needs. Owned by ``Window``."""

    _bridge : GuiBridge
    _thread : McpServerThread

    @checked
    def __init__(self : Self, window : Window, port : int) -> None:
        """Starts serving. Raises ``OSError`` if the port cannot be bound."""
        # One driver, so one ref registry, shared by every client.
        self._bridge = GuiBridge(AiDriver(window), window)
        self._thread = McpServerThread(
            self._bridge,
            port,
            loadOrCreateToken(),
            window,
        )
        self._thread.start()

    def url(self : Self) -> str:
        return f"http://{HOST}:{self._thread.port()}/mcp"

    def tokenPath(self : Self) -> str:
        return str(tokenPath())

    def stop(self : Self) -> None:
        self._thread.stop()
