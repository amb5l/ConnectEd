"""Shared types for the AI tools."""

from typing          import Any
from collections.abc import Callable
from dataclasses     import dataclass, field


@dataclass
class ToolSpec:
    name        : str
    description : str
    parameters  : dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolEntry:
    spec        : ToolSpec
    fn          : Callable
    write       : bool          # edits a document
    dev         : bool = False  # offered only in developer mode (--dev)
    destructive : bool = False  # cannot be undone
    ui          : bool = False  # changes what the user sees, not a document

