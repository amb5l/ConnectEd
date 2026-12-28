from __future__ import annotations

from typing import Self

from .....app import settings

from .host    import asDiagramScene

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...items.mixin.handle import ItemHandlesMixin


class DiagramSceneGripsMixin:
    """Grip visibility."""

    # external instance attributes
    _grip_items : list[ItemHandlesMixin]

    def initGrips(self : Self) -> None:
        self._grip_items = []
        settings().changed.connect(self.updateGrips)

    def updateGrips(self : Self) -> None:
        """Show the grips of the selected items afresh, and hide the rest."""
        self.hideGrips()
        self.updateGripsForSelection()

    def updateGripsForSelection(self : Self) -> None:
        """Show or hide only the grips of items that have joined or left the
        selection. Qt reports a change for each item that is deleted, and going
        through the whole selection each time took too long."""
        host = asDiagramScene(self)
        from ...items.mixin.handle import ItemHandlesMixin
        items = [i for i in host.selectedItems() \
                if isinstance(i, ItemHandlesMixin)]
        old = set(host._grip_items)
        new = set(items)
        for item in host._grip_items:
            if item not in new:
                item.setGripsVisible(False)
        for item in items:
            if item not in old:
                item.setGripsVisible(True)
        host._grip_items = items

    def hideGrips(self : Self) -> None:
        for item in self._grip_items:
            item.setGripsVisible(False)
        self._grip_items = []
