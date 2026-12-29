from typing            import Self, cast
from typing_extensions import override
from collections.abc   import Sequence

from PyQt6.QtCore    import QPoint, QPointF, QSizeF
from PyQt6.QtWidgets import QGraphicsItem

from ......app                        import logger

from ......core.check                 import checked

from .....dialogs.appearance import AppearanceDialog
from .....dialogs.page_setup import PageSetupDialog
from .....dialogs.properties import PropertiesDialog

from .....dialogs.items.text     import TextItemDialog
from .....dialogs.items.label    import LabelItemDialog
from .....dialogs.items.port_pin import PortPinItemDialog

from ....properties                   import PropertiesMixin

from ....items.text      import TextItem
from ....items.label     import LabelItem
from ....items.port      import PortItem
from ....items.block_pin import BlockPinItem

from ....items.mixin.presentation     import ItemPresentationMixin

from ..mouse                          import MouseModifier

from ..interaction.edit               import EditPasteInteraction

from .base  import DiagramViewState
from .mixin import ClickMixin, DragMixin


class DiagramViewStateEditSelectArea1(DiagramViewState):
    STATUS = "Select: pick the first point of the marquee"

    @override
    def mouseLeftClick(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        self.view.marquee.begin(vpos)
        self.view.state.go(self.view.stateEditSelectArea2)

    @override
    def mouseLeftDragBegin(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        self.mouseLeftClick(vpos, spos, modifiers)


class DiagramViewStateEditSelectArea2(DiagramViewState):
    STATUS = "Select: complete the marquee selection"

    @override
    def exit(self : Self) -> None:
        self.view.marquee.cancel()

    @override
    def mouseLeftClick(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        self.view.marquee.end(vpos)
        self.view._selectRect(self.view.marquee.rect(), modifiers)
        self.view.state.go(self.view.stateIdle)

    @override
    def mouseMove(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        self.view.marquee.resize(vpos)

    @override
    def mouseLeftDragCont(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        self.mouseMove(vpos, spos, modifiers)

    @override
    def mouseLeftDragEnd(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        self.mouseLeftClick(vpos, spos, modifiers)


class DiagramViewStateEditPaste(ClickMixin, DiagramViewState):
    STATUS = "Paste: select the paste position"

    @override
    @checked
    def entry(
        self  : Self,
        items : Sequence[QGraphicsItem],
        spos  : QPointF
    ) -> None:
        if len(items) > 0:
            raise ValueError("Expected no items")
        self.view.state.interact(EditPasteInteraction(
            self.view, self.view._snap(spos)
        ))


class DiagramViewStateEditDuplicate(ClickMixin, DragMixin, DiagramViewState):
    STATUS = "Duplicate: place the duplicated item(s) as required"


class DiagramViewStateEditSlide(ClickMixin, DragMixin, DiagramViewState):
    STATUS = "Slide: position the selected item(s) as required"
    SLIDE = True


class DiagramViewStateEditMove(DiagramViewStateEditSlide):
    STATUS = "Move: position the selected item(s) as required"
    SLIDE = False


class DiagramViewStateEditMoveGrip(ClickMixin, DragMixin, DiagramViewState):
    STATUS = "Resize: position the selected handle as required"


class DiagramViewStateEditMovePins(DiagramViewState):
    STATUS = "Move Pins: position the selected pin(s) as required"

    @override
    def mouseLeftClick(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        g = self.view.grid
        self._interaction().commit(spos, g.pitch if g.snap else None)
        self.view.state.go(self.view.stateIdle)

    @override
    def mouseMove(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        g = self.view.grid
        self._interaction().update(spos, g.pitch if g.snap else None)

    @override
    def mouseLeftDragCont(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        g = self.view.grid
        self._interaction().update(spos, g.pitch if g.snap else None)

    @override
    def mouseLeftDragEnd(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        g = self.view.grid
        self._interaction().commit(spos, g.pitch if g.snap else None)
        self.view.state.go(self.view.stateIdle)


class DiagramViewStateEditAdjustPolySeg(DragMixin, DiagramViewState):
    STATUS = "Adjust Polyline Segment/Arc: position the selected grip as required"


class DiagramViewStateEditAppearance(DiagramViewState):
    STATUS = "Appearance: specify changes"

    @override
    @checked
    def entry(
        self  : Self,
        items : Sequence[QGraphicsItem],
        spos  : QPointF
    ) -> None:
        items = items if items else self.view._selectedItems()
        dialog_items : list[ItemPresentationMixin] = [
            item for item in items
            if isinstance(item, ItemPresentationMixin)
        ]
        if dialog_items:
            dialog = AppearanceDialog(dialog_items, self.view)
            if dialog.exec():
                self.scene.editAppearance(
                    cast(list[QGraphicsItem], dialog_items),
                    dialog.getLineColorChoice(),
                    dialog.getLineWidthChoice(),
                    dialog.getLineStyleChoice(),
                    dialog.getFillColorChoice(),
                    dialog.getFillStyleChoice(),
                    dialog.getTextColorChoice(),
                    dialog.getTextFontChoice(),
                    dialog.getTextSizeChoice(),
                    dialog.getTextBoldChoice(),
                    dialog.getTextItalicChoice(),
                    dialog.getTextUnderlineChoice(),
                    undoable=True
                )
        else:
            logger().warning("No items selected")
        self.view.state.go(self.view.stateIdle)


class DiagramViewStateEditItemProperties(DiagramViewState):
    STATUS = "{Item} Properties: specify changes"

    @override
    @checked
    def entry(
        self  : Self,
        items : Sequence[QGraphicsItem],
        spos  : QPointF
    ) -> None:
        items = items if items else self.view._selectedItems()
        dialog_items : list[PropertiesMixin] = [
            item for item in items
            if isinstance(item, PropertiesMixin)
        ]
        if len(dialog_items) == 1:
            dialog_item = dialog_items[0]
            dialog = PropertiesDialog([dialog_item], self.view)
            if dialog.exec():
                self.scene.editProperties(dialog.getEdits(), undoable=True)
        else:
            logger().error(f"Expected 1 item, got {len(dialog_items)}")
        self.view.state.go(self.view.stateIdle)


class DiagramViewStateEditDiagramProperties(DiagramViewState):
    STATUS = "{Diagram} Properties: specify changes"

    @override
    @checked
    def entry(
        self  : Self,
        items : Sequence[QGraphicsItem],
        spos  : QPointF
    ) -> None:
        if len(items) > 0:
            raise ValueError("Expected no items")
        dialog = PropertiesDialog([self.scene], self.view)
        if dialog.exec():
            self.scene.editProperties(dialog.getEdits(), undoable=True)
        self.view.state.go(self.view.stateIdle)


class DiagramViewStateEditPageSetup(DiagramViewState):
    STATUS = "Page Setup: choose the size of the sheet"

    @override
    @checked
    def entry(
        self  : Self,
        items : Sequence[QGraphicsItem],
        spos  : QPointF
    ) -> None:
        dialog = PageSetupDialog(
            self.scene.getSheetName(),
            QSizeF(self.scene.getSheetWidth(), self.scene.getSheetHeight()),
            self.scene.itemsOutside,
            self.view
        )
        if dialog.exec():
            self.scene.editSheet(
                dialog.sheetName(), dialog.sheetSize(), undoable=True
            )
        self.view.state.go(self.view.stateIdle)


class DiagramViewStateEditQuery(DiagramViewState):
    STATUS = "Query: pick an item"

    @override
    def mouseLeftClick(
        self      : Self,
        vpos      : QPoint,
        spos      : QPointF,
        modifiers : MouseModifier
    ) -> None:
        self.view._selectClick(spos, modifiers)
        self.view.editQuery()


class DiagramViewStateEditText(DiagramViewState):
    STATUS = "Edit Text: specify changes"

    @override
    @checked
    def entry(
        self  : Self,
        items : Sequence[QGraphicsItem],
        spos  : QPointF
    ) -> None:
        items = items if items else self.view._selectedItems()
        dialog_items = [item for item in items if isinstance(item, TextItem)]
        if len(dialog_items) == 1:
            dialog_item = dialog_items[0]
            dialog = TextItemDialog(dialog_item, self.view)
            if dialog.exec():
                self.scene.editText(
                    item       = dialog_item,
                    text       = dialog.getText(),
                    block      = dialog.getBlock(),
                    rotation   = dialog.getRotation(),
                    mirror_h   = dialog.getMirrorH(),
                    mirror_v   = dialog.getMirrorV(),
                    autoflip   = dialog.getAutoflip(),
                    origin     = dialog.getOrigin(),
                    align_h    = dialog.getAlignH(),
                    align_v    = dialog.getAlignV(),
                    pad_left   = dialog.getPadLeft(),
                    pad_right  = dialog.getPadRight(),
                    pad_top    = dialog.getPadTop(),
                    pad_bottom = dialog.getPadBottom(),
                    color      = dialog.getColor(),
                    font       = dialog.getFont(),
                    size       = dialog.getSize(),
                    bold       = dialog.getBold(),
                    italic     = dialog.getItalic(),
                    underline  = dialog.getUnderline(),
                    undoable   = True
                )
        else:
            logger().error(f"Expected 1 item, got {len(dialog_items)}")
        self.view.state.go(self.view.stateIdle)


class DiagramViewStateEditLabel(DiagramViewState):
    STATUS = "Edit Label: specify changes"

    @override
    @checked
    def entry(
        self  : Self,
        items : Sequence[QGraphicsItem],
        spos  : QPointF
    ) -> None:
        if len(items) != 1:
            raise ValueError("Expected one item")
        if isinstance(item := items[0], LabelItem):
            dialog = LabelItemDialog(item, self.view)
            if dialog.exec():
                self.scene.editProperties(dialog.getEdits(), undoable=True)
        else:
            logger().warning("No label selected")
        self.view.state.go(self.view.stateIdle)


class DiagramViewStateEditPort(DiagramViewState):
    STATUS = "Edit Port: specify changes"

    @override
    @checked
    def entry(
        self  : Self,
        items : Sequence[QGraphicsItem],
        spos  : QPointF
    ) -> None:
        if len(items) != 1:
            raise ValueError("Expected one item")
        if isinstance(item := items[0], PortItem):
            dialog = PortPinItemDialog("Port", item, self.view)
            if dialog.exec():
                name = dialog.getName()
                direction = dialog.getDirection()
                self.scene.editPortPin(item, name, direction, undoable=True)
        else:
            logger().warning("No port selected")
        self.view.state.go(self.view.stateIdle)


class DiagramViewStateEditBlockPin(DiagramViewState):
    STATUS = "Edit Block Pin: specify changes"

    @override
    @checked
    def entry(
        self  : Self,
        items : Sequence[QGraphicsItem],
        spos  : QPointF
    ) -> None:
        if len(items) != 1:
            raise ValueError("Expected one item")
        if isinstance(item := items[0], BlockPinItem):
            dialog = PortPinItemDialog("Block Pin", item, self.view)
            if dialog.exec():
                name = dialog.getName()
                direction = dialog.getDirection()
                self.scene.editPortPin(item, name, direction, undoable=True)
        else:
            logger().warning("No block pin selected")
        self.view.state.go(self.view.stateIdle)
