from __future__ import annotations

from typing            import Self
from typing_extensions import override

from PyQt6.QtCore    import QRectF
from PyQt6.QtWidgets import QGraphicsView, QWidget, QVBoxLayout, QLabel
from PyQt6.QtGui     import QPainter, QResizeEvent

from ...app                           import settings

from ...core.check                    import checked

from ...domains.hdl.schematic.library import HdlSchematicLibrary

from ..graphics.scenes.symbol         import SymbolScene

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...widgets.graphics.items.symbol import SymbolDefinitionItem
    from .browser                         import LibraryBrowser


_MARGIN = 5


class LibraryPreviewScene(SymbolScene):
    """Shows a copy of one symbol definition.

    The scene owns the copy and deletes it when another symbol is shown. The
    library's own definition is never added to a scene: a scene deletes its
    items when cleared, and the library and its editors still need them.
    ``symbol()`` is the copy on show.

    A symbol scene, because symbol items draw with a diagram scene's resources.
    """

    @override
    @checked
    def setSymbol(self : Self, definition : SymbolDefinitionItem | None) -> None:
        copy = None if definition is None else definition.clone()
        super().setSymbol(copy)
        self.setSceneRect(self.symbolRect())

    def symbolRect(self : Self) -> QRectF:
        """The area the symbol covers, with its pins and visible labels."""
        symbol = self.symbol()
        if symbol is None:
            return QRectF()
        rect = symbol.sceneBoundingRect()
        for child in symbol.childItems():
            if child.isVisible():
                rect |= child.sceneBoundingRect()
                rect |= child.mapRectToScene(child.childrenBoundingRect())
        return rect


class LibraryPreviewView(QGraphicsView):
    def __init__(self : Self, parent : QWidget | None = None) -> None:
        super().__init__(parent)
        self.setInteractive(False)  # a picture of the symbol, not an editor

    def fitSymbol(self : Self) -> None:
        """Scale and centre the view so the symbol fills it, less a margin."""
        scene = self.scene()
        if not isinstance(scene, LibraryPreviewScene):
            raise RuntimeError("Bad scene")
        rect = scene.symbolRect()
        if rect.isEmpty():
            return
        viewport = self.viewport()
        if viewport is None:
            return
        width  = viewport.width()  - 2 * _MARGIN
        height = viewport.height() - 2 * _MARGIN
        if width <= 0 or height <= 0:
            return
        if rect.width() <= 0 or rect.height() <= 0:
            return
        self.resetTransform()
        scale = min(width / rect.width(), height / rect.height())
        self.scale(scale, scale)
        self.centerOn(rect.center())

    def drawBackground(
        self    : Self,
        painter : QPainter | None,
        rect    : QRectF
    ) -> None:
        if painter is None:
            return
        painter.fillRect(rect, settings().get("theme/background"))

    def resizeEvent(self : Self, event : QResizeEvent | None) -> None:
        super().resizeEvent(event)
        if isinstance(self.scene(), LibraryPreviewScene):
            self.fitSymbol()

    @checked
    def setSymbol(self : Self, symbol : SymbolDefinitionItem | None) -> None:
        scene = self.scene()
        if not isinstance(scene, LibraryPreviewScene):
            raise RuntimeError("Bad scene")
        scene.setSymbol(symbol)
        self.fitSymbol()


class LibraryPreviewPane(QWidget):
    _library : HdlSchematicLibrary
    _layout  : QVBoxLayout
    _title   : QLabel
    _view    : LibraryPreviewView
    _scene   : LibraryPreviewScene

    @checked
    def __init__(
        self    : Self,
        library : HdlSchematicLibrary,
        parent  : LibraryBrowser | None = None
    ) -> None:
        super().__init__(parent)
        self._library = library
        self._layout = QVBoxLayout(self)
        self._title = QLabel("Preview")
        self._layout.addWidget(self._title)
        self._view = LibraryPreviewView(self)
        self._scene = LibraryPreviewScene()
        self._view.setScene(self._scene)
        self._layout.addWidget(self._view)
        self.setLayout(self._layout)

    @checked
    def setSymbol(self : Self, symbol : SymbolDefinitionItem | None) -> None:
        self._view.setSymbol(symbol)
