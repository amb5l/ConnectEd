"""ConnectEd GUI tools invoked by the AI agent loop."""

from __future__ import annotations

import json

from typing import Any, Self

from ..core.check import checked
from ..core.log   import logger

from .refs  import RefRegistry
from .tools import allToolSpecs, callTool, writeToolNames
from .types import ToolSpec

from .tools.utils import confirmationPending

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..widgets.window import Window
    from .session         import AiChatSession

_PING_MESSAGE = "ConnectEd AI chat client"


class AiDriver:
    _window   : Window
    _registry : RefRegistry

    @checked
    def __init__(self : Self, window : Window) -> None:
        self._window   = window
        self._registry = RefRegistry()

    def registry(self : Self) -> RefRegistry:
        return self._registry

    @checked
    def writeToolNames(self : Self) -> frozenset[str]:
        return writeToolNames()

    @checked
    def tools(self : Self) -> list[ToolSpec]:
        specs = list(allToolSpecs())
        specs.append(
            ToolSpec(
                name        = "ping",
                description = (
                    "Health check; returns the ConnectEd AI chat client identity."
                ),
                parameters  = {
                    "type"       : "object",
                    "properties" : {},
                },
            ),
        )
        return specs

    @checked
    def call(
        self      : Self,
        name      : str,
        arguments : dict[str, Any],
        session   : AiChatSession | None = None,
    ) -> str:
        # The user is answering a confirmation: no call may run meanwhile.
        if confirmationPending():
            return json.dumps({
                "ok"    : False,
                "error" : "Waiting for the user to answer a confirmation",
            })
        if name in self.writeToolNames():
            edit_lock = self._editLock()
            if edit_lock is None or edit_lock.holder() is not session:
                return json.dumps({
                    "ok"    : False,
                    "error" : "Edit lock not held by this chat",
                })

        if name == "ping":
            return self.ping()
        # The caller is a model: no call may raise, whatever its arguments.
        try:
            return callTool(name, self._window, self._registry, arguments)
        except Exception as e:
            logger.exception(f"AI tool {name!r} failed")
            return json.dumps({
                "ok"    : False,
                "error" : f"{type(e).__name__}: {e}",
            })

    @checked
    def ping(self : Self) -> str:
        return _PING_MESSAGE

    def _editLock(self : Self):
        manager = self._window.aiManager()
        if manager is None:
            return None
        return manager.editLock()
