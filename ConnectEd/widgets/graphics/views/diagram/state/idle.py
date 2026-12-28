from typing            import Self
from typing_extensions import override
from collections.abc   import Sequence

from PyQt6.QtCore    import Qt, QPoint, QPointF
from PyQt6.QtWidgets import QGraphicsItem

from ......core.check        import checked

from ....items.grip      import GripItem, MoveGripItem, ResizeGripItem
from ....items.polyline  import PolySegItem, PolylineItem
from ....items.text      import TextItem
from ....items.label     import LabelItem
from ....items.block_pin import BlockPinItem
from ....items.edge_pin  import EdgePinItem, edgePinParent
from ....items.mixin     import ItemMixin

from ..mouse import MouseModifier

from ..interaction.edit import EditAdjustPolySegInteraction, \
                               EditDuplicateInteraction

from ..interaction.move import MoveInteraction,          \
                               MoveEdgePinsInteraction, \
                               MoveGripInteraction

from .base                   import DiagramViewState


class DiagramViewStateIdle(DiagramViewState):
    STATUS = "Idle"

    @override
    @checked
    def entry(
        self  : Self,
        items : Sequence[QGraphicsItem],
        spos  : QPointF
    ) -> None:
        self.view.interaction = None

    @override
    def mouseLeftClick(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        self.view._selectClick(spos, modifiers)

    @override
    def mouseLeftDoubleClick(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        items = self.view._itemsAt(spos)
        for item in items:
            pin = item
            while pin is not None and not isinstance(pin, BlockPinItem):
                pin = pin.parentItem()
            if isinstance(item, LabelItem) and not isinstance(pin, BlockPinItem):
                self.view.state.go(
                    self.view.stateEditLabel, item
                )
                return
            if isinstance(item, TextItem):
                self.view.state.go(self.view.stateEditText, item)
                return
            if isinstance(pin, BlockPinItem):
                self.view.editBlockPin(pin)
                return

    @override
    def mouseLeftDragBegin(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        # The cursor has already moved by the drag threshold. Hit-test the
        # press, or a thin segment is no longer under the pointer.
        press_spos = self.view.mapToScene(self.view._mouse_press_vpos)
        raw_items_at = self.view._itemsAt(press_spos)
        grips_at : list[GripItem] = []
        top_items_at = []
        for item in raw_items_at:
            if item.parentItem() is None:
                top_items_at.append(item)
            elif isinstance(item, GripItem):
                grips_at.append(item)
        # grips
        # Alt on a pin grip still moves the pin, but leaves its wires.
        alt = bool(modifiers & MouseModifier.ALT)
        if len(grips_at) == 1:
            grip = grips_at[0]
            owner = grip.item() if grip.movable() else None
            parent = edgePinParent(owner)
            pin_drag = (
                isinstance(grip, MoveGripItem | ResizeGripItem)
                and isinstance(owner, EdgePinItem)
                and parent is not None
            )
            if not alt or pin_drag:
                if grip.movable():
                    if isinstance(grip, PolySegItem):
                        # adjust polyline segment/arc
                        polyline = grip.parentItem()
                        if not isinstance(polyline, PolylineItem):
                            raise RuntimeError("Expected polyline")
                        self.interact(
                            EditAdjustPolySegInteraction(
                                self.view, polyline, grip, grip.scenePos()
                            ),
                            self.view.stateEditAdjustPolySeg
                        )
                    elif (
                        isinstance(grip, MoveGripItem | ResizeGripItem)
                        and isinstance(owner, EdgePinItem)
                        and parent is not None
                    ):
                        pins = self.view._siblingEdgePins(
                            self.scene.selectedItems(), owner
                        )
                        if owner not in pins:
                            pins = [owner]
                        self.interact(
                            MoveEdgePinsInteraction(
                                self.view, parent, pins, slide=not alt
                            ),
                            self.view.stateEditMovePins
                        )
                    elif isinstance(grip, MoveGripItem | ResizeGripItem):
                        self.interact(
                            MoveGripInteraction(
                                self.view, grip, grip.scenePos()
                            ),
                            self.view.stateEditMoveGrip
                        )
                return
        # Check for CTRL+drag duplication when starting on an item
        if (modifiers & MouseModifier.CTRL) and raw_items_at:
            # Add item under cursor to selection if not already selected
            item_at = \
                [item for item in raw_items_at if isinstance(item, ItemMixin)]
            if item_at:
                item = item_at[0]  # Get first item under cursor
                if not item.isSelected():
                    item.setSelected(True)
                # Get all currently selected items for duplication
                items = self.view._selectedItems(ItemMixin)
                if items:
                    # Pass the press position for CTRL+drag duplication
                    self.interact(
                        EditDuplicateInteraction(
                            self.view, items, self.view._snap(spos)
                        ),
                        self.view.stateEditDuplicate
                    )
                    return
        if not raw_items_at \
        and not (modifiers & (MouseModifier.CTRL | MouseModifier.SHIFT)):
            self.scene.clearSelection()
            items = []
        if not self.view._selectDrag(press_spos, modifiers):
            self.view.marquee.begin(vpos)
            self.view.state.go(self.view.stateEditSelectArea2)
            return
        items = self.scene.selectedItems()
        if items: # slide/move
            held = raw_items_at[0] if raw_items_at else None
            pins = self.view._siblingEdgePins(items, held)
            if pins:
                # move pins
                if (parent := edgePinParent(pins[0])) is None:
                    raise RuntimeError("Expected a pin that can be moved")
                self.interact(
                    MoveEdgePinsInteraction(
                        self.view, parent, pins, slide=not alt
                    ),
                    self.view.stateEditMovePins
                )
            else:
                # other move scenarios
                if items:
                    slide = not(modifiers & MouseModifier.ALT)
                    self.interact(
                        MoveInteraction(
                            self.view, items, self.view._snap(spos), slide
                        ),
                        self.view.stateEditSlide if slide else \
                        self.view.stateEditMove
                    )
        else: # start marquee selection
            self.view.marquee.begin(vpos)
            self.view.state.go(self.view.stateEditSelectArea2)

    @override
    def mouseMiddleDragBegin(self : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        if modifiers == MouseModifier.NONE:
            self.view._pan_pos = vpos
            self.view.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.view.state.go(self.view.stateViewPan2)
        elif modifiers & MouseModifier.CTRL:
            self.view.marquee.begin(vpos)
            self.view.state.go(self.view.stateViewZoomArea2)
