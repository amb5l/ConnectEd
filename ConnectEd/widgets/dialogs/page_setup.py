from typing          import Self
from collections.abc import Callable

from PyQt6.QtCore    import QSizeF
from PyQt6.QtWidgets import QButtonGroup, QComboBox, QDialog, QDoubleSpinBox, \
                            QGridLayout, QLabel, QRadioButton, QVBoxLayout, \
                            QWidget

from ...core.check import checked
from ...core.defs  import DEFS

from .components.layout.ok_cancel import OkCancelLayout


_CUSTOM   = "Custom"
_UNITS    = "In drawing units. For A4 to A0, 100 is an inch."
_MIN_SIZE = 10.0
_MAX_SIZE = 100000.0


@checked
def _standardName(size : QSizeF) -> str | None:
    """The name of the predefined sheet of this size, if there is one."""
    for name, standard in DEFS["sheets"].items():
        if abs(standard.width()  - size.width())  < 0.01 \
        and abs(standard.height() - size.height()) < 0.01:
            return name
    return None


class PageSetupDialog(QDialog):
    """Choose a predefined sheet, or give a width and height."""

    _name            : str
    _size            : QSizeF
    _outside         : Callable[[QSizeF], int]
    _standard_button : QRadioButton
    _custom_button   : QRadioButton
    _buttons         : QButtonGroup
    _standard_combo  : QComboBox
    _width_label     : QLabel
    _width_box       : QDoubleSpinBox
    _height_label    : QLabel
    _height_box      : QDoubleSpinBox
    _warning_label   : QLabel

    @checked
    def __init__(
        self    : Self,
        name    : str,
        size    : QSizeF,
        outside : Callable[[QSizeF], int],
        parent  : QWidget | None = None
    ) -> None:
        """
        ``name`` and ``size`` are those of the sheet now. ``outside`` counts
        the items that would not fit on a sheet of a given size.
        """
        super().__init__(parent)
        self._name    = name
        self._size    = size
        self._outside = outside
        self.setWindowTitle("Page Setup")
        self._standard_button = QRadioButton("&Standard")
        self._custom_button   = QRadioButton("&Custom")
        self._buttons         = QButtonGroup(self)
        self._buttons.addButton(self._standard_button)
        self._buttons.addButton(self._custom_button)
        self._standard_combo  = QComboBox()
        for standard, standard_size in DEFS["sheets"].items():
            self._standard_combo.addItem(standard, standard_size)
        self._width_label  = QLabel("&Width:")
        self._width_box    = self._sizeBox(self._width_label)
        self._height_label = QLabel("&Height:")
        self._height_box   = self._sizeBox(self._height_label)
        self._warning_label = QLabel()
        self._warning_label.setWordWrap(True)
        grid = QGridLayout()
        grid.addWidget(self._standard_button, 0, 0)
        grid.addWidget(self._standard_combo , 0, 1, 1, 2)
        grid.addWidget(self._custom_button  , 1, 0)
        grid.addWidget(self._width_label    , 1, 1)
        grid.addWidget(self._width_box      , 1, 2)
        grid.addWidget(self._height_label   , 2, 1)
        grid.addWidget(self._height_box     , 2, 2)
        layout = QVBoxLayout(self)
        layout.addLayout(grid)
        layout.addWidget(self._warning_label)
        layout.addLayout(OkCancelLayout(self))
        # start from the size, as the name can be out of step with it
        self._width_box.setValue(size.width())
        self._height_box.setValue(size.height())
        standard_name = _standardName(size)
        if standard_name is None:
            self._custom_button.setChecked(True)
        else:
            self._standard_combo.setCurrentText(standard_name)
            self._standard_button.setChecked(True)
        self._onChanged()
        self._buttons.buttonToggled.connect(self._onChanged)
        self._standard_combo.currentIndexChanged.connect(self._onChanged)
        self._width_box.valueChanged.connect(self._onChanged)
        self._height_box.valueChanged.connect(self._onChanged)

    @checked
    def sheetSize(self : Self) -> QSizeF:
        if self._standard_button.isChecked():
            return self._standard_combo.currentData()
        return QSizeF(self._width_box.value(), self._height_box.value())

    @checked
    def sheetName(self : Self) -> str:
        """The name that goes with the size. A name of the user's own is kept
        with the size it was given to."""
        size = self.sheetSize()
        if (standard_name := _standardName(size)) is not None:
            return standard_name
        if size == self._size and self._name not in DEFS["sheets"]:
            return self._name
        return _CUSTOM

    @checked
    def _sizeBox(self : Self, label : QLabel) -> QDoubleSpinBox:
        box = QDoubleSpinBox()
        box.setRange(_MIN_SIZE, _MAX_SIZE)
        box.setSingleStep(10.0)
        box.setToolTip(_UNITS)
        label.setBuddy(box)
        return box

    def _onChanged(self : Self) -> None:
        standard = self._standard_button.isChecked()
        self._standard_combo.setEnabled(standard)
        for widget in (
            self._width_label , self._width_box,
            self._height_label, self._height_box
        ):
            widget.setEnabled(not standard)
        size = self.sheetSize()
        if standard:  # a starting point for a custom size
            for box, value in (
                (self._width_box , size.width()),
                (self._height_box, size.height())
            ):
                box.blockSignals(True)
                box.setValue(value)
                box.blockSignals(False)
        count = self._outside(size)
        self._warning_label.setText(
            "" if count == 0 else
            "1 item will not fit on this sheet." if count == 1 else
            f"{count} items will not fit on this sheet."
        )
