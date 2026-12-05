"""Opaque object reference registry for AI tool arguments."""

from __future__ import annotations


from typing      import Any, Self
from dataclasses import dataclass, field

from PyQt6.QtCore import QObject

from ..core.check import checked


def refKind(ref : str) -> str | None:
    if ":" not in ref:
        return None
    return ref.split(":", 1)[0]


@dataclass
class RefRegistry:
    _next_id : int = 0
    _by_ref  : dict[str, Any] = field(default_factory=dict)
    _by_id   : dict[tuple[str, int], str] = field(default_factory=dict)

    @checked
    def issue(self : Self, kind : str, obj : Any) -> str:
        """A ref for ``obj``. The same object always gets the same ref."""
        if not kind or ":" in kind:
            raise ValueError(f"Invalid ref kind: {kind!r}")
        # The registry keeps ``obj`` alive, so its id cannot be reused while
        # the ref exists; the identity check covers a ref that was dropped.
        key = (kind, id(obj))
        known = self._by_id.get(key)
        if known is not None and self._by_ref.get(known) is obj:
            return known
        self._next_id += 1
        ref = f"{kind}:{self._next_id}"
        self._by_ref[ref] = obj
        self._by_id[key] = ref
        if isinstance(obj, QObject):
            obj.destroyed.connect(lambda *, r=ref : self._drop(r))
        return ref

    @checked
    def resolve(
        self : Self,
        ref  : str,
        kind : str | None = None,
    ) -> Any | None:
        ref_kind = refKind(ref)
        if ref_kind is None:
            return None
        if kind is not None and ref_kind != kind:
            return None
        return self._by_ref.get(ref)

    @checked
    def drop(self : Self, ref : str) -> None:
        self._drop(ref)

    def _drop(self : Self, ref : str) -> None:
        obj = self._by_ref.pop(ref, None)
        if obj is not None:
            kind = refKind(ref) or ""
            if self._by_id.get((kind, id(obj))) == ref:
                del self._by_id[(kind, id(obj))]
