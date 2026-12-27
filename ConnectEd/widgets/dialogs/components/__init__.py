from typing import Self

from PyQt6.QtCore import QSize

from ....resources  import getIconPath

from ....core.check import checked
from ....core.icon  import getDefaultIconSize, CharIconSingleton, SvgIconSingleton


_custom_icon_size : QSize | None = None

@checked
def customIconSize() -> QSize:
    global _custom_icon_size
    if _custom_icon_size is None:
        s = getDefaultIconSize()
        if s == 0:  # there is no application yet: do not keep this size
            return QSize(0, 0)
        _custom_icon_size = QSize(s * 2, s)
    return _custom_icon_size


class NoChangeIcon(SvgIconSingleton):
    PATH = getIconPath("no_change.svg")

    @property
    def SIZE(self : Self) -> QSize:
        return customIconSize()


class DefaultIcon(SvgIconSingleton):
    PATH = getIconPath("default.svg")

    @property
    def SIZE(self : Self) -> QSize:
        return customIconSize()


class QueryIcon(CharIconSingleton):
    FONT_FAMILY = "Arial"
    CHAR = "?"

    @property
    def SIZE(self : Self) -> QSize:
        return customIconSize()
