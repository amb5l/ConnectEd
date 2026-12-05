"""The bearer token that every MCP request must carry.

The token is generated once and kept in a file, so a client's stored
configuration stays valid when the app restarts. This module does not import
the MCP SDK: the stdio shim will read the token too.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets

from typing          import Any, Self
from collections.abc import Awaitable, Callable, MutableMapping
from pathlib         import Path

from PyQt6.QtCore import QStandardPaths

from ...core.defs     import APP_NAME
from ...core.settings import SETTINGS_DIR_ENV

TOKEN_FILENAME    = "mcp-token"
INSTANCE_FILENAME = "mcp-server.json"

_Scope   = MutableMapping[str, Any]
_Message = MutableMapping[str, Any]
_Receive = Callable[[], Awaitable[_Message]]
_Send    = Callable[[_Message], Awaitable[None]]
_AsgiApp = Callable[[_Scope, _Receive, _Send], Awaitable[None]]


def dataDir() -> Path:
    """Where the token lives: beside the settings when those are redirected."""
    if settings_dir := os.environ.get(SETTINGS_DIR_ENV):
        return Path(settings_dir)
    base = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.GenericDataLocation
    )
    return Path(base) / APP_NAME


def tokenPath() -> Path:
    return dataDir() / TOKEN_FILENAME


def loadOrCreateToken() -> str:
    """The stored token. Creates it, readable by the user only, if missing."""
    path = tokenPath()
    if path.is_file():
        if token := path.read_text(encoding="ascii").strip():
            return token
    token = secrets.token_urlsafe(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(token, encoding="ascii")
    os.chmod(path, 0o600)  # on Windows the per-user directory is the protection
    return token


def instancePath() -> Path:
    return dataDir() / INSTANCE_FILENAME


def writeInstance(port : int) -> None:
    """Record where this process serves MCP, for the stdio shim to find."""
    path = instancePath()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"port" : port, "pid" : os.getpid()}),
        encoding="ascii",
    )


def removeInstance() -> None:
    """Remove the record, unless a later instance has replaced it."""
    if (instance := readInstance()) is not None and instance["pid"] == os.getpid():
        instancePath().unlink(missing_ok=True)


def readInstance() -> dict[str, int] | None:
    """The port and pid of the instance last started, or None."""
    try:
        fields = json.loads(instancePath().read_text(encoding="ascii"))
        return {"port" : int(fields["port"]), "pid" : int(fields["pid"])}
    except (OSError, ValueError, KeyError, TypeError):
        return None


class BearerTokenMiddleware:
    """ASGI middleware: answer 401 unless the request carries the token."""

    _app      : _AsgiApp
    _expected : bytes

    def __init__(self : Self, app : _AsgiApp, token : str) -> None:
        self._app      = app
        self._expected = f"Bearer {token}".encode("ascii")

    async def __call__(
        self    : Self,
        scope   : _Scope,
        receive : _Receive,
        send    : _Send,
    ) -> None:
        if scope["type"] == "http":
            given = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(given, self._expected):
                await send({
                    "type"    : "http.response.start",
                    "status"  : 401,
                    "headers" : [
                        (b"content-type", b"text/plain; charset=utf-8"),
                        (b"www-authenticate", b"Bearer"),
                    ],
                })
                await send({
                    "type" : "http.response.body",
                    "body" : b"Missing or wrong bearer token",
                })
                return
        await self._app(scope, receive, send)
