"""Tells clients that the list of resources changed.

A client asks for these notices with ``subscriptions/listen`` (MCP protocol
2026-07-28 and later), and the SDK then advertises ``resources.listChanged``
to it. A client on an older protocol version is not told: the SDK has no
way to send it the notice, so it must list the resources again itself.
"""

from __future__ import annotations

import asyncio

from typing import Any, Self

from mcp.server.subscriptions import InMemorySubscriptionBus, ListenHandler, \
                                     ResourcesListChanged


class ResourceChanges:
    _bus     : InMemorySubscriptionBus
    _handler : ListenHandler
    _loop    : asyncio.AbstractEventLoop | None

    def __init__(self : Self) -> None:
        self._bus     = InMemorySubscriptionBus()
        self._handler = ListenHandler(self._bus)
        self._loop    = None

    async def listen(self : Self, ctx : Any, params : Any) -> Any:
        """Serves ``subscriptions/listen``: one call is one client listening."""
        # Notices must be published on the server's event loop. This is
        # where it becomes known, and before then nobody is listening.
        self._loop = asyncio.get_running_loop()
        return await self._handler(ctx, params)

    def announce(self : Self) -> None:
        """Send the notice to every listening client. Call from any thread."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            asyncio.run_coroutine_threadsafe(
                self._bus.publish(ResourcesListChanged()), loop
            )
        except RuntimeError:
            pass  # the server stopped between the check and the call
