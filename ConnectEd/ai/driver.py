"""Runs the AI tools on behalf of a caller such as the MCP server."""

from __future__ import annotations

import json

from typing import Any, Self

from ..core.check import checked
from ..core.log   import logger

from .refs  import RefRegistry
from .tools import callTool

from .tools.utils import confirmationPending

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..widgets.window import Window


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
    def call(self : Self, name : str, arguments : dict[str, Any]) -> str:
        # The user is answering a confirmation: no call may run meanwhile.
        if confirmationPending():
            return json.dumps({
                "ok"    : False,
                "error" : "Waiting for the user to answer a confirmation",
            })
        # The caller is a model: no call may raise, whatever its arguments.
        try:
            return callTool(name, self._window, self._registry, arguments)
        except Exception as e:
            logger.exception(f"AI tool {name!r} failed")
            return json.dumps({
                "ok"    : False,
                "error" : f"{type(e).__name__}: {e}",
            })
