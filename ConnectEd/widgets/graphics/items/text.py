from __future__ import annotations

from typing            import Self
from typing_extensions import override
from dataclasses       import dataclass

from ....core.types import NoChange, NO_CHANGE

from .role      import DecorativeItem
from .base_text import BaseTextItem, \
                       BaseTextAppearanceState, BaseTextAppearanceChange


class TextItem(DecorativeItem, BaseTextItem):
    pass


@dataclass
class TextState(BaseTextAppearanceState):
    # fromItem builds the rest first, then fills these in
    text  : str  = ""
    block : bool = False

    @override
    @classmethod
    def fromItem(cls, item : BaseTextItem) -> Self:
        inst = super().fromItem(item)
        inst.text = item.text()
        inst.block = item.block()
        return inst


@dataclass
class TextChange(BaseTextAppearanceChange):
    text  : str           | NoChange = NO_CHANGE
    block : bool          | NoChange = NO_CHANGE
