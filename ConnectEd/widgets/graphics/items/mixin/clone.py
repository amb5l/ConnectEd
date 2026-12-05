from __future__ import annotations

from typing import Self, cast

from PyQt6.QtWidgets import QGraphicsItem

from .....core.check import checked

from ...properties   import PropertiesMixin

from ..protocols     import FreshItemConstructor

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..label import LabelItem


class ItemCloneMixin:
    @checked
    def clone(self : Self) -> Self:
        """Create a clone of this item with a new UUID."""
        from ..port_pin import PortPinLineItem, PortPinPathItem
        if not isinstance(self, QGraphicsItem):
            raise TypeError("Bad host")
        constructor = cast(FreshItemConstructor[Self], self.__class__)
        clone_item = constructor(fresh=False)
        if not isinstance(clone_item, QGraphicsItem):
            raise TypeError("Bad clone")
        # clone properties and their labels
        if isinstance(self, PropertiesMixin):
            if not isinstance(clone_item, PropertiesMixin):
                raise TypeError("Bad clone")
            for name, source_property in self.properties.items():
                if source_property.isInherent():
                    clone_property = clone_item.properties[name]
                    clone_property.setValue(source_property.value())
                else:
                    clone_property = clone_item.propertyAdd(
                        name,
                        source_property.kind(),
                        source_property.value(raw = True)
                    )
                    if clone_property is None:
                        raise ValueError(
                            f"Failed to add property {name}"
                        )
                for source_label in self.labelItems(source_property):
                    dest_label = clone_item.labelAdd(clone_property)
                    _copyPropertyDisplay(source_label, dest_label)
        # clone pins (each pin clones its own properties and displays)
        for source_child in self.childItems():
            if isinstance(source_child, PortPinLineItem | PortPinPathItem):
                clone_pin = source_child.clone()
                clone_pin.setParentItem(clone_item)
        self._cloneAfter(clone_item)
        if isinstance(clone_item, PropertiesMixin):
            clone_item.setPropertiesLive(True)
        return cast(Self, clone_item)

    def _cloneAfter(self : Self, clone : ItemCloneMixin) -> None:
        """Hook for subclasses to copy geometry not covered by properties."""
        pass


def copyPropertiesAndLabels(
    source : PropertiesMixin,
    dest   : PropertiesMixin,
) -> None:
    """Make an item's properties and their labels those of another item of
    the same kind, in place: the item and its children stay what they are."""
    for name, old in list(dest.properties.items()):
        if old.isCustom():
            dest.propertyDelete(name)
    for name, source_property in source.properties.items():
        if source_property.isInherent():
            dest_property = dest.properties.get(name)
            if dest_property is None or not dest_property.isInherent():
                continue
            dest_property.setValue(source_property.value())
            for label in list(dest.labelItems(dest_property)):
                dest.labelRemove(label)
        else:
            added = dest.propertyAdd(
                name, source_property.kind(), source_property.value(raw = True)
            )
            if added is None:
                continue
            dest_property = added
        for source_label in source.labelItems(source_property):
            _copyPropertyDisplay(source_label, dest.labelAdd(dest_property))


def _copyPropertyDisplay(
    source : LabelItem,
    dest   : LabelItem,
) -> None:
    dest.setVisible       ( source.isVisible()     )
    dest.setCleat         ( source.cleat()         )
    dest.setPos           ( source.pos()           )
    dest.setRotation      ( source.rotation()      )
    dest.setMirrorH       ( source.mirrorH()       )
    dest.setMirrorV       ( source.mirrorV()       )
    dest.setAutoflip      ( source.autoflip()      )
    dest.setOrigin        ( source.origin()        )
    dest.setAlignH        ( source.alignH()        )
    dest.setAlignV        ( source.alignV()        )
    dest.setWidth         ( source.width()         )
    dest.setHeight        ( source.height()        )
    dest.setPadLeft       ( source.padLeft()       )
    dest.setPadRight      ( source.padRight()      )
    dest.setPadTop        ( source.padTop()        )
    dest.setPadBottom     ( source.padBottom()     )
    dest.setTextColor     ( source.textColor()     )
    dest.setTextFont      ( source.textFont()      )
    dest.setTextSize      ( source.textSize()      )
    dest.setTextBold      ( source.textBold()      )
    dest.setTextItalic    ( source.textItalic()    )
    dest.setTextUnderline ( source.textUnderline() )
