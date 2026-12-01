"""undoMacro: one undo step, always closed, rolled back on failure."""

import pytest

from PyQt6.QtGui import QUndoCommand, QUndoStack

from ConnectEd.core.undo import maybeUndoMacro, undoMacro


class _Append(QUndoCommand):
    def __init__(self, log : list[int], value : int) -> None:
        super().__init__(f"append {value}")
        self._log   = log
        self._value = value

    def redo(self) -> None:
        self._log.append(self._value)

    def undo(self) -> None:
        self._log.remove(self._value)


def test_macro_is_one_undo_step() -> None:
    stack = QUndoStack()
    log : list[int] = []
    with undoMacro(stack, "two"):
        stack.push(_Append(log, 1))
        stack.push(_Append(log, 2))
    assert log == [1, 2]
    assert stack.count() == 1
    stack.undo()
    assert log == []


def test_exception_closes_macro_and_rolls_back() -> None:
    stack = QUndoStack()
    log : list[int] = []
    with pytest.raises(RuntimeError, match="half way"):
        with undoMacro(stack, "fails"):
            stack.push(_Append(log, 1))
            raise RuntimeError("half way")
    assert log == [], "commands applied before the failure must be undone"

    # The macro is closed: Qt ignores undo() while a macro is open.
    stack.push(_Append(log, 3))
    assert log == [3]
    stack.undo()
    assert log == []


def test_maybe_undo_macro_not_undoable_pushes_nothing() -> None:
    stack = QUndoStack()
    with maybeUndoMacro(stack, "plain", undoable=False):
        pass
    assert stack.count() == 0
