from __future__ import annotations

from typing            import Self
from typing_extensions import override
from collections.abc   import Sequence

from PyQt6.QtWidgets import QWidget, QDialog, QMessageBox, QVBoxLayout

from ....core.check import checked

from ...graphics.properties import (
    PropertyPending, PropertyAndLabelsEdit, PropertyAdd, PropertyChange,
    PropertiesMixin, propertyNameError
)

from ...graphics.items.gate  import LogicGateItem
from ...graphics.items.label import LabelItem

from ..components.layout.ok_cancel import OkCancelLayout

from .editor import PropertiesEditorWidget, PropertiesEditorTabWidget


OwnerStore = dict[PropertiesMixin, list[PropertyPending]]


class PropertiesDialog(QDialog):
    """
    Dialog for editing properties.
    """

    _store       : dict[str, OwnerStore]
    _main_widget : PropertiesEditorWidget | PropertiesEditorTabWidget

    @checked
    def __init__(
        self   : Self,
        owners : Sequence[PropertiesMixin],
        parent : QWidget             | None = None
    ) -> None:
        # initialize dialog
        super().__init__(parent)
        # check for no owners
        if len(owners) == 0:
            raise ValueError("No items")
        # process/filter owners
        owner_set = set(owners)
        clean_owners : list[PropertiesMixin] = []
        for owner in owner_set:
            if not isinstance(owner, PropertiesMixin):
                continue
            if isinstance(owner, LabelItem):
                # exclude scene labels
                if (label_owner := owner.owner()) is None:
                    continue
                # exclude labels whose parent is present
                if label_owner in owner_set:
                    continue
            clean_owners.append(owner)
        # process items into items_dict
        owner_dict : dict[str, list[PropertiesMixin]] = {}
        for owner in clean_owners:
            owner_type_name = owner.description()
            owner_dict.setdefault(owner_type_name, []).append(owner)
        # build store of property and text states for each owner type
        self._store = {}
        for owner_type_name in owner_dict.keys():
            self._store[owner_type_name] = {}
            for owner in owner_dict[owner_type_name]:
                self._store[owner_type_name][owner] = []
                for property in owner.properties.values():
                    property_draft = PropertyPending(property)
                    self._store[owner_type_name][owner].append(property_draft)
        # set window title
        item_types = list(owner_dict.keys())
        if len(owners) == 1:
            title = f"{item_types[0]} Properties"
        elif len(item_types) == 1:
            title = f"{item_types[0]} Properties ({len(owners)} items)"
        else:
            title = f"Properties ({len(owners)} items)"
        self.setWindowTitle(title)
        # create main widget
        if len(owner_dict.keys()) == 1:
            owner_store = list(self._store.values())[0]
            self._main_widget = PropertiesEditorWidget(owner_store)
        else:
            self._main_widget = PropertiesEditorTabWidget(self._store)
        # buttons
        ok_cancel_layout = OkCancelLayout(self)
        # create layout
        layout = QVBoxLayout(self)
        layout.addWidget(self._main_widget)
        layout.addLayout(ok_cancel_layout)
        self.setLayout(layout)

    @override
    def accept(self : Self) -> None:
        """Stay open if a new name or a gate's inputs cannot be used, and say
        why."""
        for edit in self.getEdits():
            if isinstance(edit.edit, PropertyAdd):
                name = edit.edit.state.name
            elif isinstance(edit.edit, PropertyChange):
                name = edit.edit.name
                if isinstance(edit.owner, LogicGateItem) \
                and edit.property is edit.owner.properties["Inputs"] \
                and (error := edit.owner.inputsError(edit.edit.value)) is not None:
                    QMessageBox.warning(self, "Inputs", error)
                    return
            else:
                continue
            if isinstance(name, str) \
            and (error := propertyNameError(name)) is not None:
                QMessageBox.warning(self, "Property name", error)
                return
        super().accept()

    @checked
    def getEdits(self : Self) -> list[PropertyAndLabelsEdit]:
        edits : list[PropertyAndLabelsEdit] = []
        for owner_store in self._store.values():
            for owner, store_properties in owner_store.items():
                for store_property in store_properties:
                    if (edit := store_property.getEdit(owner)) is not None:
                        edits.append(edit)
        return edits
