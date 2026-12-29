from __future__ import annotations

from typing            import Self
from typing_extensions import override

from PyQt6.QtCore    import QPointF, QRectF, QSizeF, QXmlStreamWriter
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsRectItem, QMenu
from PyQt6.QtGui     import QAction

from ....core.check import checked
from ....core.defs  import PITCH
from ....core.types import RectHandleId, DataKind

from ..properties        import PropertySpec, PropertiesMixin, propertySpecs

from .part       import PartItemMixin
from .role       import DecorativeItem, FunctionalItem
from .symbol_pin import SymbolPinItem
from .mixin      import ItemMixin

from .mixin.presentation import ItemPresentationMixin
from .mixin.select       import ItemSelectMixin
from .mixin.handle       import ItemRectHandlesMixin
from .mixin.edge_loc     import ItemEdgeLocParentMixin
from .mixin.transform    import ItemTransformMixin
from .mixin.change       import ItemChangeMixin
from .mixin.clone        import ItemCloneMixin, _copyPropertyDisplay, \
                                copyPropertiesAndLabels
from .mixin.xml          import ItemXmlMixin
from .mixin.menu         import ItemMenuMixin

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..views.diagram import DiagramView


# Tags of the graphics that can be drawn inside a symbol.
_DECORATION_TAGS = frozenset({"Line", "Rectangle", "Ellipse", "Polyline", "Text"})


def isDecoration(item : QGraphicsItem) -> bool:
    """Whether an item is a graphic of a kind that can be drawn in a symbol."""
    return isinstance(item, ItemXmlMixin) \
        and type(item).xmlTag() in _DECORATION_TAGS


class SymbolBaseItem(
    FunctionalItem,
    ItemEdgeLocParentMixin,
    ItemMixin,
    ItemPresentationMixin,
    ItemSelectMixin,
    ItemRectHandlesMixin,
    ItemChangeMixin,
    ItemCloneMixin,
    ItemXmlMixin,
    ItemMenuMixin,
    PropertiesMixin,
    PartItemMixin,
    QGraphicsRectItem
):
    # class attributes
    _ORIGIN = RectHandleId.TOP_LEFT
    _PROPERTIES_VHDL = {
        "VHDL Library" : PropertySpec["SymbolBaseItem"](
            kind = DataKind.STR,
            getter = lambda self: self.vhdlLibrary(),
            setter = lambda self, value: self.setVhdlLibrary(value),
            tip = (
                "Library containing the component or entity e.g. 'unisim' "
                "(default is 'work')."
            )
        ),
        "VHDL Package" : PropertySpec["SymbolBaseItem"](
            kind   = DataKind.STR,
            getter = lambda self: self.vhdlPackage(),
            setter = lambda self, value: self.setVhdlPackage(value),
            tip = (
                "Package containing the component e.g. 'vcomponents', "
                "'pkg.subpkg'. Leave empty for entity instantiation."
            )
        ),
        "VHDL Architecture" : PropertySpec["SymbolBaseItem"](
            kind   = DataKind.STR,
            getter = lambda self: self.vhdlArchitecture(),
            setter = lambda self, value: self.setVhdlArchitecture(value),
            tip = (
                "Name of the architecture, required for entity "
                "instantiation. Leave empty for component instantiation."
            )
        )
    }
    _PROPERTIES = PartItemMixin._PROPERTIES_PART | _PROPERTIES_VHDL

    @override
    @classmethod
    def resourcesName(cls : type[Self]) -> str:
        return "Symbol"

    # instance attributes
    _vhdl_library      : str
    _vhdl_package      : str
    _vhdl_architecture : str

    @checked
    def __init__(self : Self, fresh : bool = True) -> None:
        super().__init__()
        self.initPart()
        self.initItem(fresh)
        self._verilog_library          = ""
        self._verilog_name             = ""
        self._vhdl_instantiation_style = ""
        self._vhdl_library             = ""
        self._vhdl_package             = ""
        self._vhdl_name                = ""
        self._vhdl_architecture        = ""

    def width(self : Self) -> float:
        return self.rect().width()

    @checked
    def setWidth(self : Self, width : float) -> None:
        width, _height = self.clipEdgeSize(width, self.height())
        rect = self.rect()
        rect.setWidth(width)
        self.setRect(rect)

    def height(self : Self) -> float:
        return self.rect().height()

    @checked
    def setHeight(self : Self, height : float) -> None:
        _width, height = self.clipEdgeSize(self.width(), height)
        rect = self.rect()
        rect.setHeight(height)
        self.setRect(rect)

    def handleRect(self : Self) -> QRectF:
        return self.rect()

    def decorations(self : Self) -> list[QGraphicsItem]:
        """The graphics drawn inside the symbol: its lines, rectangles,
        ellipses, polylines and text. Not its pins or its property labels."""
        return [child for child in self.childItems() if isDecoration(child)]

    def propertySyncCustomFrom(
        self       : Self,
        definition : SymbolBaseItem,
    ) -> None:
        """Replace the custom properties, and their labels, with the
        definition's."""
        for name, prop in list(self.properties.items()):
            if prop.isCustom():
                self.propertyDelete(name)
        for name, source in definition.properties.items():
            if not source.isCustom():
                continue
            added = self.propertyAdd(
                name, source.kind(), source.value(raw = True)
            )
            if added is None:
                continue
            for source_label in definition.labelItems(source):
                dest_label = self.labelAdd(added)
                _copyPropertyDisplay(source_label, dest_label)

    def _copyContentFrom(self : Self, source : SymbolBaseItem) -> None:
        """Replace the outline, pins and decorations with copies of the
        source's. Properties and their labels are left alone."""
        old = [
            child for child in self.childItems()
            if isinstance(child, SymbolPinItem)
        ] + self.decorations()
        for child in old:
            # Unparenting alone leaves it in the scene, as a top-level item.
            child.setParentItem(None)
            if (scene := child.scene()) is not None:
                scene.removeItem(child)
        for child in source.childItems():
            if isinstance(child, SymbolPinItem):
                child.clone().setParentItem(self)
        # after the pins, so that they are put back on the new edges
        self.setRect(source.rect())
        for child in source.decorations():
            if isinstance(child, ItemCloneMixin):
                clone = child.clone()
                if isinstance(clone, QGraphicsItem):
                    clone.setParentItem(self)

    @override
    def _cloneAfter(self : Self, clone : ItemCloneMixin) -> None:
        """The outline and the decorations are not properties, so copy them
        here. The pins are already on the clone, and setRect puts them back
        on its edges."""
        if not isinstance(clone, SymbolBaseItem):
            raise TypeError("Bad clone")
        clone.setRect(self.rect())
        for child in self.decorations():
            if isinstance(child, ItemCloneMixin):
                copy = child.clone()
                if isinstance(copy, QGraphicsItem):
                    copy.setParentItem(clone)

    @checked
    def setRect(self : Self, rect : QRectF) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        super().setRect(rect)
        self.refreshEdgeLocs()
        if hasattr(self, "_handles"):
            self.updateHandlePositions()

    @override
    @checked
    def moveHandleBy(self : Self, id : RectHandleId, d : QPointF) -> None:
        d = self.clipHandleDelta(id, d)
        self.rewriteEdgeOffsets(id, d)
        if id == RectHandleId.MIDDLE_CENTER:
            self.moveBy(d.x(), d.y())
            return
        origin = self.transformOriginPoint()
        p1 = self.pos() - origin
        p2 = p1 + self.rect().bottomRight()
        x1, y1 = p1.x(), p1.y()
        x2, y2 = p2.x(), p2.y()
        match id:
            case RectHandleId.TOP_LEFT:
                x1 += d.x()
                y1 += d.y()
            case RectHandleId.TOP_CENTER:
                y1 += d.y()
            case RectHandleId.TOP_RIGHT:
                y1 += d.y()
                x2 += d.x()
            case RectHandleId.MIDDLE_LEFT:
                x1 += d.x()
            case RectHandleId.MIDDLE_RIGHT:
                x2 += d.x()
            case RectHandleId.BOTTOM_LEFT:
                x1 += d.x()
                y2 += d.y()
            case RectHandleId.BOTTOM_CENTER:
                y2 += d.y()
            case RectHandleId.BOTTOM_RIGHT:
                x2 += d.x()
                y2 += d.y()
            case _:
                raise ValueError(f"Invalid handle: {id}")
        rect = self.rect()
        rect.setSize(QSizeF(
            max(abs(x2 - x1), PITCH),
            max(abs(y2 - y1), PITCH)
        ))
        self.setRect(rect)
        self.setPos(QPointF(min(x1, x2), min(y1, y2)) + self.transformOriginPoint())

    # HDL properties

    def vhdlLibrary(self : Self) -> str:
        return self._vhdl_library

    @checked
    def setVhdlLibrary(self : Self, vhdl_library : str) -> None:
        self._vhdl_library = vhdl_library
        if isinstance(self, PropertiesMixin):
            self.properties["VHDL Library"].notify()

    def vhdlPackage(self : Self) -> str:
        return self._vhdl_package

    @checked
    def setVhdlPackage(self : Self, vhdl_package : str) -> None:
        self._vhdl_package = vhdl_package
        if isinstance(self, PropertiesMixin):
            self.properties["VHDL Package"].notify()

    def vhdlArchitecture(self : Self) -> str:
        return self._vhdl_architecture

    @checked
    def setVhdlArchitecture(self : Self, vhdl_architecture : str) -> None:
        self._vhdl_architecture = vhdl_architecture
        if isinstance(self, PropertiesMixin):
            self.properties["VHDL Architecture"].notify()

    @override
    @checked
    def ctxMenuItems(
        self : Self,
        view : DiagramView,
        spos : QPointF
    ) -> list[QAction | QMenu]:
        return [
            view.action("Properties...", lambda: view.editItemProperties(self))
        ]

    @override
    def _resourceKey(self : Self) -> tuple[bool, bool]:
        from ..scenes.symbol import SymbolScene
        return (isinstance(self.scene(), SymbolScene), self.isSelected())


class SymbolDefinitionItem(SymbolBaseItem):
    # class attributes
    # The outline's size is the definition's alone: an instance takes its
    # outline from its definition. Read before the pins, which are children.
    _PROPERTIES_SIZE = {
        "Width" : PropertySpec["SymbolDefinitionItem"](
            kind   = DataKind.FLOAT,
            getter = lambda self: self.width(),
            setter = lambda self, value: self.setWidth(value)
        ),
        "Height" : PropertySpec["SymbolDefinitionItem"](
            kind   = DataKind.FLOAT,
            getter = lambda self: self.height(),
            setter = lambda self, value: self.setHeight(value)
        )
    }
    _PROPERTIES = \
        propertySpecs(SymbolBaseItem._PROPERTIES) | \
        propertySpecs(_PROPERTIES_SIZE)
    _XML_CHILDREN = frozenset({"SymbolPin", "Label"}) | _DECORATION_TAGS

    @override
    def toXmlChildren(
        self : Self,
        xw   : QXmlStreamWriter,
        *,
        pins : bool = True
    ) -> None:
        super().toXmlChildren(xw, pins=pins)
        for child in self.decorations():
            if isinstance(child, ItemXmlMixin):
                child.toXml(xw)

    @override
    @checked
    def ctxMenuItems(
        self : Self,
        view : DiagramView,
        spos : QPointF
    ) -> list[QAction | QMenu]:
        return [
            view.action("Add Pin...", lambda: view.placeSymbolPin()),
            view.separator(),
            *super().ctxMenuItems(view, spos)
        ]

    @checked
    def syncFromDefinition(self : Self, item : SymbolDefinitionItem) -> None:
        """Take everything but the name from an edited copy: its outline,
        pins and decorations, its properties and their labels.

        The name is the key the symbol is kept under, so it is for whoever
        keeps the symbol to change (``SymbolsMixin.commitSymbol``).
        """
        self._copyContentFrom(item)
        prev_live = self.propertiesLive()
        self.setPropertiesLive(False)
        try:
            for name, source in item.properties.items():
                if not source.isInherent():
                    continue
                dest = self.properties[name]
                # the outline is copied above, with the pins in step
                if name not in ("Name", "Width", "Height"):
                    dest.setValue(source.value())
                for label in list(self.labelItems(dest)):
                    self.labelRemove(label)
                for source_label in item.labelItems(source):
                    _copyPropertyDisplay(source_label, self.labelAdd(dest))
            self.propertySyncCustomFrom(item)
            ItemXmlMixin.fromXmlRefresh(self)
        finally:
            self.setPropertiesLive(prev_live)


class SymbolInstanceItem(ItemTransformMixin, SymbolBaseItem):
    # class attributes
    _PROPERTIES = \
        propertySpecs(SymbolBaseItem._PROPERTIES) | \
        propertySpecs(ItemTransformMixin._PROPERTIES_RECT_ORIGIN) | \
        propertySpecs(ItemTransformMixin._PROPERTIES_NO_ORIGIN)
    _XML_CHILDREN = frozenset({"Label"})

    # instance attributes
    _definition : SymbolDefinitionItem | None = None  # master symbol definition

    def definition(self : Self) -> SymbolDefinitionItem | None:
        return self._definition

    def _matchPins(
        self       : Self,
        definition : SymbolDefinitionItem,
    ) -> tuple[
        list[tuple[SymbolPinItem, SymbolPinItem]],
        list[SymbolPinItem],
        list[SymbolPinItem]
    ]:
        """Pair this instance's pins with the definition's, by name.

        Returns the pairs (mine, the definition's), the definition's pins that
        this instance has no pin for, and this instance's pins that the
        definition no longer has. Pins of the same name pair up in order.
        """
        mine = [c for c in self.childItems() if isinstance(c, SymbolPinItem)]
        pairs : list[tuple[SymbolPinItem, SymbolPinItem]] = []
        added : list[SymbolPinItem] = []
        for source in definition.childItems():
            if not isinstance(source, SymbolPinItem):
                continue
            match = next((p for p in mine if p.name() == source.name()), None)
            if match is None:
                added.append(source)
            else:
                mine.remove(match)
                pairs.append((match, source))
        return pairs, added, mine

    def pinsNotIn(self : Self, definition : SymbolDefinitionItem) -> list[SymbolPinItem]:
        """This instance's pins that the definition no longer has, which
        synchronising with it will remove."""
        return self._matchPins(definition)[2]

    def _syncPinsFrom(self : Self, definition : SymbolDefinitionItem) -> None:
        """Make the pins those of the definition, keeping each pin that the
        definition still has by name, so that what is wired to it stays
        wired. Only a pin the definition no longer has is removed."""
        pairs, added, removed = self._matchPins(definition)
        for pin in removed:
            pin.setParentItem(None)
            if (scene := pin.scene()) is not None:
                scene.removeItem(pin)
        for pin, source in pairs:
            copyPropertiesAndLabels(source, pin)
            pin.setLoc(source.loc())
        for source in added:
            source.clone().setParentItem(self)

    @override
    @checked
    def toXml(self : Self, xw : QXmlStreamWriter) -> None:
        """
        Serialize the instance to XML: properties, position, labels.
        """
        self.toXmlBegin(xw)
        self.toXmlChildren(xw, pins=False)
        self.toXmlEnd(xw)

    def propertySyncInherentFrom(
        self       : Self,
        definition : SymbolDefinitionItem,
    ) -> None:
        """Copy definition inherent values. Placement stays on the instance."""
        skip = {"X", "Y", "Rotation", "MirrorH", "MirrorV", "Origin"}
        for name, source in definition.properties.items():
            if name in skip or not source.isInherent():
                continue
            dest = self.properties.get(name)
            if dest is None or not dest.isInherent():
                continue
            dest.setValue(source.value())

    def addMissingLabelsFrom(
        self       : Self,
        definition : SymbolDefinitionItem,
    ) -> None:
        """Add definition labels the instance does not already have."""
        for name, source in definition.properties.items():
            dest = self.properties.get(name)
            if dest is None:
                continue
            source_labels = definition.labelItems(source)
            dest_labels   = self.labelItems(dest)
            for source_label in source_labels[len(dest_labels):]:
                dest_label = self.labelAdd(dest)
                _copyPropertyDisplay(source_label, dest_label)

    def removeLabelsNotIn(
        self       : Self,
        definition : SymbolDefinitionItem,
    ) -> None:
        """Remove instance labels whose property is not on the definition."""
        defined = set(definition.properties)
        for label in list(self.labelItems()):
            name = self.propertyName(label.property())
            if name not in defined:
                self.labelRemove(label)

    def syncLabelsFrom(
        self       : Self,
        definition : SymbolDefinitionItem,
    ) -> None:
        """Reset instance label placement to match the definition."""
        for name, source in definition.properties.items():
            dest = self.properties.get(name)
            if dest is None:
                continue
            source_labels = definition.labelItems(source)
            dest_labels   = self.labelItems(dest)
            for source_label, dest_label in zip(
                source_labels, dest_labels, strict = False
            ):
                _copyPropertyDisplay(source_label, dest_label)

    @checked
    def syncFromDefinition(
        self         : Self,
        definition   : SymbolDefinitionItem,
        *,
        inherent     : bool = False,
        custom       : bool = False,
        label_add    : bool = False,
        label_remove : bool = False,
        label_reset  : bool = False,
        content      : bool = True,
    ) -> None:
        """
        Synchronize this instance with its definition.

        Always rebinds _definition.
        Instance specific inherent properties (position etc) are not touched.

        inherent     — copy definition inherent property values
        custom       — remove custom properties and their labels
        label_add    — add definition labels missing from instance
        label_remove — remove instance labels not in definition
        label_reset  — reset instance label positions to match definition
        content      — reset rectangle, pins and decorations from definition.
                       A pin the definition still has by name is updated in
                       place, so that a wire on it stays on it.
        """
        def _clearChildren(cls : type) -> None:
            for child in self.childItems():
                if isinstance(child, cls):
                    child.setParentItem(None)
                    scene = self.scene()
                    if scene is not None:
                         scene.removeItem(child)

        def _cloneChildren(cls : type) -> None:
            for child in definition.childItems():
                if isinstance(child, cls) and isinstance(child, ItemCloneMixin):
                    clone = child.clone()
                    clone.setParentItem(self)

        self._definition = definition  # bind to definition
        prev_live = self.propertiesLive()
        self.setPropertiesLive(False)
        try:
            if inherent:
                self.propertySyncInherentFrom(definition)
            if custom:
                self.propertySyncCustomFrom(definition)
            if label_add:
                self.addMissingLabelsFrom(definition)
            if label_remove:
                self.removeLabelsNotIn(definition)
            if label_reset:
                self.syncLabelsFrom(definition)
            if content:
                self.setRect(definition.rect())
                self._syncPinsFrom(definition)
                _clearChildren(DecorativeItem)
                _cloneChildren(DecorativeItem)
            ItemXmlMixin.fromXmlRefresh(self)
        finally:
            self.setPropertiesLive(prev_live)
