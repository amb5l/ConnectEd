"""Undo stack helpers."""

from collections.abc import Iterator
from contextlib      import contextmanager

from PyQt6.QtGui import QUndoStack


@contextmanager
def undoMacro(stack : QUndoStack, text : str) -> Iterator[None]:
    """Group the commands pushed inside the block into one undo step.

    The macro is always closed, so an exception never leaves the stack inside
    an open macro. If the block raises, the commands it already applied are
    undone, so a failed edit leaves the document as it was. The exception is
    then re-raised.
    """
    stack.beginMacro(text)
    try:
        yield
    except BaseException:
        stack.endMacro()
        stack.undo()
        raise
    stack.endMacro()


@contextmanager
def maybeUndoMacro(
    stack    : QUndoStack,
    text     : str,
    undoable : bool,
) -> Iterator[None]:
    """``undoMacro`` when ``undoable``; otherwise run the block as it is."""
    if not undoable:
        yield
        return
    with undoMacro(stack, text):
        yield
