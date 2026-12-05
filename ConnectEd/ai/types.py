"""Shared types for the AI chat agent loop."""

from typing          import Any
from collections.abc import Callable
from dataclasses     import dataclass, field
from enum            import Enum


class ChatEventType(Enum):
    TOKEN     = "token"
    TOOL_CALL = "tool_call"
    DONE      = "done"
    ERROR     = "error"


@dataclass
class ToolSpec:
    name        : str
    description : str
    parameters  : dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolEntry:
    spec        : ToolSpec
    fn          : Callable
    write       : bool
    dev         : bool = False  # offered only in developer mode (--dev)
    destructive : bool = False  # cannot be undone, so the user is asked first


@dataclass
class ToolCall:
    id        : str
    name      : str
    arguments : dict[str, Any] = field(default_factory=dict)


@dataclass
class ChatMessage:
    role         : str
    content      : str
    tool_call_id : str | None            = None
    tool_name    : str | None            = None
    tool_calls   : list[ToolCall] | None = None


@dataclass
class ChatEvent:
    type      : ChatEventType
    content   : str             = ""
    tool_call : ToolCall | None = None
    error     : str      | None = None
