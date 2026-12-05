from __future__ import annotations

from typing import Self

from PyQt6.QtWidgets import QStatusBar, QLabel

from ...core.check import checked

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from . import Window


class StatusBar(QStatusBar):
    status : QLabel
    xy     : QLabel
    zoom   : QLabel
    select : QLabel
    mcp    : QLabel

    @checked
    def __init__(self : Self, parent : Window) -> None:
        super().__init__(parent)
        self.status = QLabel("Initializing...")
        self.xy     = QLabel("?,?")
        self.zoom   = QLabel("? %")
        self.select = QLabel("0 items selected")
        self.addWidget(self.status)
        self.addPermanentWidget(self.xy)
        self.addPermanentWidget(self.zoom)
        self.addPermanentWidget(self.select)
        # Shown while the MCP server runs, so the user knows that an outside
        # agent may be editing.
        self.mcp = QLabel("")
        self.mcp.hide()
        self.addPermanentWidget(self.mcp)

    def setMcp(self : Self, text : str, tip : str = "") -> None:
        """Show the MCP server's state; an empty text hides it."""
        self.mcp.setText(text)
        self.mcp.setToolTip(tip)
        self.mcp.setVisible(bool(text))
