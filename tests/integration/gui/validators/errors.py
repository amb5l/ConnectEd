"""An error in the middle of an interaction cancels it (review §5.1 #1)."""

from __future__ import annotations

from PyQt6.QtCore    import Qt, QEvent, QPointF, QSizeF
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui     import QMouseEvent

from ConnectEd.scripting import Window

from ConnectEd.core.excepthook import takeUncaughtErrors

from ConnectEd.widgets.graphics.items.rectangle import RectangleItem

from .context_menu import _newDiagramView

MESSAGE = "deliberate error during a slide"


def validateErrorRecovery(window : Window) -> None:
    """Leaves a modified diagram open (validateUnsavedClose discards it)."""
    doc, view = _newDiagramView(window)
    scene = doc._object
    rect = RectangleItem(QPointF(100, 100), QSizeF(120, 80))
    scene.addItems([rect], undoable=True)
    pos = rect.pos()
    takeUncaughtErrors()

    view.editSlide([rect], rect.pos())
    interaction = view.interaction
    assert interaction is not None, "Slide did not start"

    def failingUpdate(*args : object, **kwargs : object) -> None:
        raise RuntimeError(MESSAGE)
    interaction.update = failingUpdate  # type: ignore[method-assign]

    # Through Qt, as a real mouse move: the error escapes a virtual method.
    viewport = view.viewport()
    assert viewport is not None
    local = QPointF(view.mapFromScene(pos + QPointF(30, 30)))
    QApplication.sendEvent(viewport, QMouseEvent(
        QEvent.Type.MouseMove,
        local,
        QPointF(viewport.mapToGlobal(local.toPoint())),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    ))
    QApplication.processEvents()

    errors = takeUncaughtErrors()
    assert [str(e) for e in errors] == [MESSAGE], f"expected the error, got {errors}"
    assert view.interaction is None, "the interaction was not cancelled"
    assert view.state is view.stateIdle, "the view did not return to idle"
    assert rect.pos() == pos, "the cancelled slide moved the item"
