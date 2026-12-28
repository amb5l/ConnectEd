from __future__ import annotations

from typing          import Self
from collections.abc import Sequence

from PyQt6.QtCore    import Qt, QPointF, QRectF, QPoint
from PyQt6.QtWidgets import QGraphicsItem
from PyQt6.QtGui     import QPainterPath, QAction, QCursor

from .....app              import settings, window

from .....core.check       import checked

from ....menu              import Menu

from ...items.edge_pin import EdgePinItem, edgePinParent

from ...items.mixin.select import ItemSelectMixin

from .defs  import DiagramViewLayer
from .mouse import MouseModifier
from .host  import asDiagramView


class DiagramViewPrivateMixin:

    @checked
    def _itemsCenter(
        self  : Self,
        items : QGraphicsItem | Sequence[QGraphicsItem]
    ) -> QPointF:
        """Return scene center of the item set."""
        if isinstance(items, QGraphicsItem):
            items = [items]
        items_rect : QRectF | None = None
        for item in items:
            item_rect = item.mapToScene(item.boundingRect()).boundingRect()
            items_rect = item_rect if items_rect is None else \
                items_rect.united(item_rect)
        if items_rect is None:
            raise ValueError("No items")
        return items_rect.center()

    @checked
    def _pan(self : Self, delta : QPointF) -> None:
        host = asDiagramView(self)
        if (viewport := host.viewport()) is None:
            raise TypeError("No viewport")
        lrect = host.mapToScene(viewport.rect()).boundingRect()  # Scene coords
        pan = QPointF(lrect.width()  * delta.x(), lrect.height() * delta.y())
        transform = host.transform()
        pdelta = QPointF(transform.m11() * pan.x(), transform.m22() * pan.y())
        if (horizontal_scroll_bar := host.horizontalScrollBar()) is None:
            raise TypeError("No horizontal scroll bar")
        horizontal_scroll_bar.setValue(
            horizontal_scroll_bar.value() - int(pdelta.x())
        )
        if (vertical_scroll_bar := host.verticalScrollBar()) is None:
            raise TypeError("No vertical scroll bar")
        vertical_scroll_bar.setValue(
            vertical_scroll_bar.value() - int(pdelta.y())
        )
        host._mouse_vpos = host.mapFromGlobal(QCursor.pos())
        host._mouse_spos = host.mapToScene(host._mouse_vpos)

    @checked
    def _zoomAbs(self : Self, abs : int | float) -> None:
        host = asDiagramView(self)
        abs = max(abs, settings().get("display/zoom/min"))
        abs = min(abs, settings().get("display/zoom/max"))
        host._zoom = abs
        host.resetTransform()
        host.scale(host._zoom, host._zoom)
        host._showZoom()

    def _showZoom(self : Self) -> None:
        """Show this view's zoom in the status bar."""
        host = asDiagramView(self)
        window().statusBar().zoom.setText(f"{host._zoom * 100:.2f}%")

    @checked
    def _zoomRel(self : Self, rel : int | float) -> None:
        host = asDiagramView(self)
        host._zoomAbs(host._zoom * rel)

    @checked
    def _zoomRelMouse(self : Self, rel : int | float) -> None:
        host = asDiagramView(self)
        vpos_old = host._mouse_vpos
        spos_old = host._mouse_spos
        host._zoomRel(rel)
        vpos_new = host.mapFromScene(spos_old)
        delta = vpos_new - vpos_old
        if (horizontal_scroll_bar := host.horizontalScrollBar()) is None:
            raise TypeError("No horizontal scroll bar")
        horizontal_scroll_bar.setValue(
            horizontal_scroll_bar.value() + delta.x()
        )
        if (vertical_scroll_bar := host.verticalScrollBar()) is None:
            raise TypeError("No vertical scroll bar")
        vertical_scroll_bar.setValue(
            vertical_scroll_bar.value() + delta.y()
        )

    @checked
    def _zoomRect(self : Self, rect : QRectF) -> None:
        host = asDiagramView(self)
        if (viewport := host.viewport()) is None:
            raise TypeError("No viewport")
        factor = min(
            viewport.width()  / rect.width(),
            viewport.height() / rect.height()
        ) * (1 - settings().get("display/zoom/padding"))
        host._zoomAbs(factor)
        host.centerOn(rect.center())

    @checked
    def _round2nearest(self : Self, x : float, n : float) -> float:
        return round(x / n) * n

    @checked
    def _snap(self : Self, pos : QPointF) -> QPointF:
        host = asDiagramView(self)
        return QPointF(
            host._round2nearest(pos.x(), host.grid.pitch.x()),
            host._round2nearest(pos.y(), host.grid.pitch.y())
        ) if host.grid.snap else pos

    @checked
    def _setLayer(self : Self, layer : DiagramViewLayer) -> None:
        host = asDiagramView(self)
        host.layer = layer
        if (scene := host.scene()) is None:
            return
        for item in scene.items():
            item.setFlag(
                QGraphicsItem.GraphicsItemFlag.ItemIsSelectable,
                item.zValue() in layer.value
            )
            item.setSelected(False)

    @checked
    def _itemsAt(self : Self, pos : QPoint | QPointF) -> list[QGraphicsItem]:
        host = asDiagramView(self)
        if host.scene() is None:
            raise RuntimeError("No scene")
        if isinstance(pos, QPointF):
            pos = host.mapFromScene(pos)
        items = host.items(pos)
        return [
            i for i in items
            if i.zValue() in host.layer.value \
                and i.acceptedMouseButtons() != Qt.MouseButton.NoButton
        ]

    @checked
    def _siblingEdgePins(
        self  : Self,
        items : list[QGraphicsItem],
        held  : QGraphicsItem | None = None
    ) -> list[EdgePinItem]:
        """The pins among the items, if they can be moved together: all on one
        block, or on the symbol being edited, with nothing else but their own
        parts. Otherwise none.

        The pin that is ``held``, by itself or by one of its parts, comes
        first: that is the one that follows the pointer. Selected items are in
        no order of their own."""
        pins : list[EdgePinItem] = []
        common_parent = None
        for item in items:
            if not isinstance(item, EdgePinItem):
                continue
            if (item_parent := edgePinParent(item)) is None:
                return []
            if common_parent is None:
                common_parent = item_parent
            elif item_parent != common_parent:
                return []  # more than one block - no go
            pins.append(item)
        if common_parent is None:
            return []
        for item in items:
            if item in pins:
                continue
            parent = item.parentItem()
            while parent is not None and parent not in pins:
                parent = parent.parentItem()
            if parent not in pins:
                return []
        while held is not None and held not in pins:
            held = held.parentItem()
        pins.sort(key=lambda pin: pin is not held)  # the rest keep their order
        return pins

    @checked
    def _selectRect(
        self      : Self,
        rect      : QRectF,
        modifiers : MouseModifier
    ) -> None:
        host = asDiagramView(self)
        if (scene := host.scene()) is None:
            raise RuntimeError("No scene")
        toggle = modifiers & (MouseModifier.CTRL | MouseModifier.SHIFT) \
            == MouseModifier.CTRL
        path = QPainterPath()
        path.addRect(rect)
        scene.blockSignals(True)
        if toggle:
            items = scene.items(
                path,
                Qt.ItemSelectionMode.IntersectsItemShape,
                Qt.SortOrder.AscendingOrder,
                host.viewportTransform()
            )
            for item in items:
                item.setSelected(not item.isSelected())
        else:
            scene.setSelectionArea(
                path,
                Qt.ItemSelectionOperation.AddToSelection,
                Qt.ItemSelectionMode.IntersectsItemShape,
                host.transform()
            )
        scene.blockSignals(False)
        scene.selectionChanged.emit()

    @checked
    def _selectClick(
        self      : Self,
        pos       : QPointF,
        modifiers : MouseModifier
    ) -> None:
        host = asDiagramView(self)
        if (scene := host.scene()) is None:
            raise RuntimeError("No scene")
        items = [
            i for i in host._itemsAt(pos) if i.flags()
                & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
        ]
        selected_items = scene.selectedItems()
        # ctrl = toggle selection of (top) item
        # shift = add (top) item to selection set
        # alt = show a menu to choose between multiple items at point
        choice = modifiers & MouseModifier.ALT
        modifiers = modifiers & (MouseModifier.CTRL | MouseModifier.SHIFT)
        fresh = modifiers == MouseModifier.NONE
        toggle = modifiers & MouseModifier.CTRL
        # helper function
        def _selectItem(item : QGraphicsItem) -> None:
            if fresh:
                if [item] != selected_items:
                    scene.clearSelection()
                elif isinstance(item, ItemSelectMixin) and item.isSelected():
                    item.cycleSelectMode()
                    return
            item.setSelected(not item.isSelected() if toggle else True)
        # perform selection
        if len(items) > 1 and choice: # multiple choice case
            # The item under the pointer in the menu is shown selected, so
            # start each time from the selection as it was.
            modes = {
                item: item.selectMode() for item in selected_items
                if isinstance(item, ItemSelectMixin)
            }
            def _restore() -> None:
                for item in scene.selectedItems():
                    if item not in selected_items:
                        item.setSelected(False)
                for item in selected_items:
                    item.setSelected(True)
                for item, mode in modes.items():
                    item.setSelectMode(mode)
            # build and display selection choices menu (top down item order)
            menu = Menu(host)
            menu.setStyleSheet("""
                QMenu::item {
                    padding-left: 8px;
                    padding-right: 8px;
                    padding-top: 4px;
                    padding-bottom: 4px;
                }
                QMenu::item:selected {
                    background: palette(highlight);
                    color: palette(highlighted-text);
                }
            """)
            def _onHover(action : QAction) -> None:
                _restore()
                _selectItem(action.data())
            for item in items:
                text = f"{item.__class__.__name__.replace('Item', '')}"
                action = QAction(text, menu)
                action.setData(item)
                menu.addAction(action)
            menu.hovered.connect(_onHover)
            menu.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            menu.setFocus()
            chosen = menu.exec(host.mapToGlobal(host.mapFromScene(pos)))
            _restore()
            if chosen is not None:
                _selectItem(chosen.data())
            menu.deleteLater()
        elif items: # single or top item case
            _selectItem(items[0])
        elif fresh:
            scene.clearSelection()

    @checked
    def _selectDrag(
        self      : Self,
        pos       : QPointF,
        modifiers : MouseModifier
    ) -> bool:
        """
        Select the top selectable item at ``pos``.
        Returns False when nothing there is selectable; the caller marquees.
        """
        host = asDiagramView(self)
        if (scene := host.scene()) is None:
            raise RuntimeError("No scene")
        items = [
            i for i in host._itemsAt(pos) if i.flags()
                & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
        ]
        # shift = add (top) item to selection set
        # (alt is used to change drag mode, ctrl is used for cloning)
        fresh = modifiers & MouseModifier.SHIFT == MouseModifier.NONE
        # perform selection
        if items:
            item = items[0]
            if fresh and not item.isSelected():
                scene.clearSelection()
            item.setSelected(True)
            return True
        # a marquee with shift adds to the selection, and with ctrl toggles
        if not modifiers & (MouseModifier.CTRL | MouseModifier.SHIFT):
            scene.clearSelection()
        return False

    @checked
    def _selectedItems(
        self       : Self,
        item_types : type | tuple[type, ...] | None = None
    ) -> list[QGraphicsItem]:
        host = asDiagramView(self)
        if (scene := host.scene()) is None:
            return []
        return [
            i for i in scene.selectedItems()
            if item_types is None or isinstance(i, item_types)
        ]

