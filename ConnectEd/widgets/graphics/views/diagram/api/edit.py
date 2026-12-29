from __future__ import annotations

from typing          import Self
from collections.abc import Sequence

from PyQt6.QtCore    import QPoint, QPointF
from PyQt6.QtWidgets import QApplication, QGraphicsItem
from PyQt6.QtGui     import QCursor

from ......core.check import checked
from ......core.types import NoChange, NO_CHANGE, AlignH, AlignV, \
                             HandleId, RectHandleId

from ....query  import QueryWindow
from ....scenes import withScene

from ....items.port      import PortItem
from ....items.block_pin import BlockPinItem
from ....items.edge_pin  import EdgePinItem, edgePinParent
from ....items.segment   import SegmentItem
from ....items.symbol    import SymbolDefinitionItem

from ..interaction import RotateItemMixin
from ..host        import asDiagramView

from ..interaction.edit import EditDuplicateInteraction
from ..interaction.move import MoveInteraction, MoveGripInteraction, \
                               MoveEdgePinsInteraction

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ....scenes.diagram   import DiagramScene
    from ....items.grip       import GripItem
    from ....items.text       import TextItem
    from ....items.port_pin   import PortPinMixin, PortPinPathItem
    from ....items.symbol_pin import SymbolPinItem


class DiagramViewApiEditMixin:
    # Undo, Redo, Cut, Delete and Duplicate during an interaction only cancel
    # it: they would otherwise act on its preview. Choosing them again does the
    # edit.

    _query_windows : list[QueryWindow]

    @withScene
    @checked
    def editUndo(self : Self, scene : DiagramScene) -> None:
        if not scene.endInteractions():
            scene.undo()

    @withScene
    @checked
    def editRedo(self : Self, scene : DiagramScene) -> None:
        if not scene.endInteractions():
            scene.redo()

    @checked
    def editRepeat(self : Self) -> None:
        raise NotImplementedError("editRepeat not implemented")

    @withScene
    @checked
    def editCancel(self : Self, scene : DiagramScene) -> None:
        host = asDiagramView(self)
        scene.clearSelection()
        host.state.go(host.stateIdle)

    @withScene
    @checked
    def editCut(self : Self, scene : DiagramScene) -> None:
        host = asDiagramView(self)
        if not scene.endInteractions():
            scene.editCut(host._snap(host._mouse_spos), undoable=True)

    @withScene
    @checked
    def editCopy(self : Self, scene : DiagramScene) -> None:
        host = asDiagramView(self)
        scene.editCopy(host._snap(host._mouse_spos))

    @checked
    def editPaste(self : Self) -> None:
        host = asDiagramView(self)
        host.state.go(host.stateEditPaste)

    @withScene
    @checked
    def editDelete(self : Self, scene : DiagramScene) -> None:
        if not scene.endInteractions():
            scene.editDelete(undoable=True)

    @withScene
    @checked
    def editDuplicate(
        self  : Self,
        scene : DiagramScene,
        pos   : QPointF | None = None
    ) -> None:
        """Start placing a copy of the selection. It is held by ``pos``, a
        point on the originals, which defaults to their centre."""
        host = asDiagramView(self)
        if scene.endInteractions() or not scene.canDuplicate():
            return
        items = scene._duplicableItems(scene.selectedItems())
        if pos is None:
            pos = host._snap(host._itemsCenter(items))
        interaction = EditDuplicateInteraction(host, items, pos)
        interaction.update(host._snap(host._mouse_spos))
        host.state.interact(interaction, host.stateEditDuplicate)

    @checked
    def editSelectArea(self : Self) -> None:
        host = asDiagramView(self)
        host.state.go(host.stateEditSelectArea1)

    @withScene
    @checked
    def editSelectAll(self : Self, scene : DiagramScene) -> None:
        host = asDiagramView(self)
        if host.interaction is not None:
            return  # items being placed or moved are in the scene too
        scene.editSelectAll()

    @checked
    def editSlide(
        self  : Self,
        items : QGraphicsItem | Sequence[QGraphicsItem],
        pos   : QPointF       | None = None
    ) -> None:
        host = asDiagramView(self)
        if pos is None:  # a point at (0, 0) is false
            pos = host._snap(host._itemsCenter(items))
        host.state.interact(
            MoveInteraction(host, items, pos, True), host.stateEditSlide
        )

    @checked
    def editMove(
        self  : Self,
        items : QGraphicsItem | Sequence[QGraphicsItem],
        pos   : QPointF       | None = None
    ) -> None:
        host = asDiagramView(self)
        if pos is None:  # a point at (0, 0) is false
            pos = host._snap(host._itemsCenter(items))
        host.state.interact(
            MoveInteraction(host, items, pos, False), host.stateEditMove
        )

    @checked
    def editMoveGrip(
        self : Self,
        grip : GripItem,
        pos  : QPointF
    ) -> None:
        host = asDiagramView(self)
        host.state.interact(
            MoveGripInteraction(host, grip, pos), host.stateEditMoveGrip
        )

    @checked
    def editMovePins(
        self  : Self,
        pin   : EdgePinItem,
        slide : bool = True
    ) -> None:
        """Move a pin round the outline of its block, or of the symbol being
        edited, with any selected sibling pins. Slide keeps the pins' wires
        attached; Move leaves them."""
        host = asDiagramView(self)
        if (parent := edgePinParent(pin)) is None:
            raise TypeError("Pin cannot be moved")
        scene = parent.scene()
        selected = scene.selectedItems() if scene is not None else []
        pins = host._siblingEdgePins(selected, pin)
        if pin not in pins:
            pins = [pin]
        host.state.interact(
            MoveEdgePinsInteraction(host, parent, pins, slide=slide),
            host.stateEditMovePins
        )

    def _rotateTargets(
        self  : Self,
        scene : DiagramScene,
        items : QGraphicsItem | list[QGraphicsItem] | None,
        pos   : QPoint        | QPointF             | None,
    ) -> tuple[list[QGraphicsItem], QPointF | None]:
        """The items to rotate and the point to rotate them about.

        ``items`` defaults to the selection, less the parts of selected items,
        which turn with their item. One item turns in place. Several turn as a
        group about ``pos``, which defaults to their centre. Either way the
        pivot is snapped to the grid if snap is on, so that items on the grid
        stay on it. The parts of other items (labels, pins) only ever turn in
        place. A wire has no place to turn in, so a selection with a wire in
        it always turns as a group, and any such parts are left out of it.
        The outline in the symbol editor does not turn.
        """
        host = asDiagramView(self)
        if items is None:
            selected = scene._selectedItems()
            items = [item for item in selected if item.parentItem() not in selected]
        elif not isinstance(items, list):
            items = [items]
        items = [item for item in items if not isinstance(item, SymbolDefinitionItem)]
        if any(isinstance(item, SegmentItem) for item in items):
            items = [item for item in items if item.parentItem() is None]
        elif len(items) < 2 \
        or any(item.parentItem() is not None for item in items):
            return items, None
        if pos is None:
            pos = host._itemsCenter(items)
        elif isinstance(pos, QPoint):
            pos = host.mapToScene(pos)
        return items, host._snap(pos)

    @withScene
    @checked
    def editRotateCW(
        self  : Self,
        scene : DiagramScene,
        items : QGraphicsItem | list[QGraphicsItem] | None = None,
        pos   : QPoint        | QPointF             | None = None
    ) -> None:
        host = asDiagramView(self)
        if host.interaction:  # interaction in progress
            if isinstance(host.interaction, RotateItemMixin):
                host.interaction.rotateCW()
            return
        items, pos = self._rotateTargets(scene, items, pos)
        if items:
            scene.editRotateCW(items, pos, undoable=True)

    @withScene
    @checked
    def editRotateCCW(
        self  : Self,
        scene : DiagramScene,
        items : QGraphicsItem | list[QGraphicsItem] | None = None,
        pos   : QPoint        | QPointF             | None = None
    ) -> None:
        host = asDiagramView(self)
        if host.interaction:  # interaction in progress
            if isinstance(host.interaction, RotateItemMixin):
                host.interaction.rotateCCW()
            return
        items, pos = self._rotateTargets(scene, items, pos)
        if items:
            scene.editRotateCCW(items, pos, undoable=True)

    @withScene
    @checked
    def editAssignOrigin(
        self   : Self,
        scene  : DiagramScene,
        item   : QGraphicsItem,
        handle : HandleId
    ) -> None:
        scene.editAssignOrigin(item, handle, undoable=True)

    @checked
    def editAppearance(
        self  : Self,
        items : QGraphicsItem | Sequence[QGraphicsItem] | None = None
    ) -> None:
        host = asDiagramView(self)
        host.state.go(host.stateEditAppearance, items)

    @checked
    def editItemProperties(
        self  : Self,
        items : QGraphicsItem | Sequence[QGraphicsItem] | None = None
    ) -> None:
        host = asDiagramView(self)
        host.state.go(host.stateEditItemProperties, items)

    @checked
    def editDiagramProperties(self : Self) -> None:
        host = asDiagramView(self)
        host.state.go(host.stateEditDiagramProperties)

    @checked
    def editPageSetup(self : Self) -> None:
        host = asDiagramView(self)
        host.state.go(host.stateEditPageSetup)

    @withScene
    @checked
    def editQuery(
        self  : Self,
        scene : DiagramScene,
        vpos  : QPoint | None = None
    ) -> None:
        host = asDiagramView(self)
        if vpos is None:
            initial_items = scene.selectedItems()
            items = []
            # add (unselected) children
            def _addChildren(item : QGraphicsItem) -> None:
                if item in items:
                    return
                items.append(item)
                for child in item.childItems():
                    _addChildren(child)
            for item in initial_items:
                _addChildren(item)
        else:
            items = host._itemsAt(vpos)
        query_window = QueryWindow(items)
        # keep the window, and forget those that have been closed
        host._query_windows = [
            w for w in getattr(host, "_query_windows", []) if w.isVisible()
        ] + [query_window]
        query_window.adjustSize()
        mouse_pos = QCursor.pos()
        window_size = query_window.size()
        window_width = window_size.width()
        window_height = window_size.height()
        final_x = mouse_pos.x() - window_width // 2
        final_y = mouse_pos.y() - window_height // 2
        if (primary_screen := QApplication.primaryScreen()) is None:
            raise ValueError("Primary screen is None")
        screen = primary_screen.availableGeometry()
        screen_width = screen.width()
        screen_height = screen.height()
        final_x = max(0, min(final_x, screen_width - window_width))
        final_y = max(0, min(final_y, screen_height - window_height))
        query_window.move(final_x, final_y)
        query_window.show()
        query_window.raise_()
        query_window.activateWindow()

    @checked
    def editPort(
        self : Self,
        item : PortItem
    ) -> None:
        host = asDiagramView(self)
        host.state.go(host.stateEditPort, [item])

    @checked
    def editBlockPin(
        self : Self,
        item : BlockPinItem
    ) -> None:
        host = asDiagramView(self)
        host.state.go(host.stateEditBlockPin, [item])

    @withScene
    @checked
    def editPinNc(
        self   : Self,
        scene  : DiagramScene,
        item   : PortPinMixin,
        enable : bool
    ) -> None:
        if enable == item.nc():
            return
        scene.editPinNc(item, enable, undoable=True)

    @withScene
    @checked
    def editPinDot(
        self   : Self,
        scene  : DiagramScene,
        item   : PortPinPathItem,
        enable : bool
    ) -> None:
        if enable == item.dot():
            return
        scene.editPinDot(item, enable, undoable=True)

    @withScene
    @checked
    def editPinClk(
        self   : Self,
        scene  : DiagramScene,
        item   : SymbolPinItem,
        enable : bool
    ) -> None:
        if enable == item.clock():
            return
        scene.editPinClk(item, enable, undoable=True)

    @checked
    def editTextDialog(self : Self, item : TextItem) -> None:
        host = asDiagramView(self)
        host.state.go(host.stateEditText, [item])

    @withScene
    @checked
    def editText(
        self     : Self,
        scene    : DiagramScene,
        item     : TextItem,
        mirror_h : bool         | NoChange = NO_CHANGE,
        mirror_v : bool         | NoChange = NO_CHANGE,
        origin   : RectHandleId | NoChange = NO_CHANGE,
        align_h  : AlignH       | NoChange = NO_CHANGE,
        align_v  : AlignV       | NoChange = NO_CHANGE,
        width    : float        | NoChange = NO_CHANGE,
        height   : float        | NoChange = NO_CHANGE,
    ) -> None:
        scene.editText(
            item     = item,
            mirror_h = mirror_h,
            mirror_v = mirror_v,
            origin   = origin,
            align_h  = align_h,
            align_v  = align_v,
            width    = width,
            height   = height,
            undoable = True
        )

    @checked
    def editLabelDialog(
        self : Self,
        item : QGraphicsItem
    ) -> None:
        host = asDiagramView(self)
        host.state.go(host.stateEditLabel, [item])
