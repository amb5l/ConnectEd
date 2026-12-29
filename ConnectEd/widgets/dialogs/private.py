from __future__ import annotations

from typing          import Any
from collections.abc import Sequence
from dataclasses     import fields

from ...core.check import checked
from ...core.types import NO_CHANGE

from ..graphics.presentation import LineThemes, LineOverrides, \
                                    FillThemes, FillOverrides, \
                                    TextThemes, TextOverrides

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..graphics.items.mixin.presentation import ItemPresentationMixin


@checked
def _combinedValue(
    items       : list[ItemPresentationMixin],
    method_name : str
) -> Any:
    result = None
    for item in items:
        if (method := getattr(item, method_name, None)) is not None:
            value = method()
            result = \
                value if result is None else \
                result if result == value else \
                NO_CHANGE
    return result


def _common(values : Sequence[Any]) -> dict[str, Any]:
    """What dataclasses of one type agree on, field by field: NO_CHANGE where
    they differ."""
    first = values[0]
    return {
        field.name: getattr(first, field.name) if all(
            getattr(value, field.name) == getattr(first, field.name)
            for value in values[1:]
        ) else NO_CHANGE
        for field in fields(first)
    }


def _lineThemes(items : list[ItemPresentationMixin]) -> LineThemes:
    themes = [item.lineTheme() for item in items if item.hasLine()]
    if len(themes) == 0:
        raise TypeError("No line items")
    return LineThemes(**_common(themes))


def _lineOverrides(items : list[ItemPresentationMixin]) -> LineOverrides:
    overrides = [item.lineOverride() for item in items if item.hasLine()]
    if len(overrides) == 0:
        raise TypeError("No line items")
    return LineOverrides(**_common(overrides))


def _fillThemes(items : list[ItemPresentationMixin]) -> FillThemes:
    themes = [item.fillTheme() for item in items if item.hasFill()]
    if len(themes) == 0:
        raise TypeError("No fill items")
    return FillThemes(**_common(themes))


def _fillOverrides(items : list[ItemPresentationMixin]) -> FillOverrides:
    overrides = [item.fillOverride() for item in items if item.hasFill()]
    if len(overrides) == 0:
        raise TypeError("No fill items")
    return FillOverrides(**_common(overrides))


def _textThemes(items : list[ItemPresentationMixin]) -> TextThemes:
    themes = [item.textTheme() for item in items if item.hasText()]
    if len(themes) == 0:
        raise TypeError("No text items")
    return TextThemes(**_common(themes))


def _textOverrides(items : list[ItemPresentationMixin]) -> TextOverrides:
    overrides = [item.textOverride() for item in items if item.hasText()]
    if len(overrides) == 0:
        raise TypeError("No text items")
    return TextOverrides(**_common(overrides))


__all__ = [
    "_combinedValue",
    "_lineThemes", "_lineOverrides",
    "_fillThemes", "_fillOverrides",
    "_textThemes", "_textOverrides"
]
