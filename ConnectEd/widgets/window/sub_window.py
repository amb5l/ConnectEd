from typing import Self

from PyQt6.QtCore    import Qt
from PyQt6.QtWidgets import QMdiSubWindow, QWidget
from PyQt6.QtGui     import QCloseEvent

from ...app        import logger

from ...core.check import checked
from ...core.doc   import DocBinding


class DocSubWindow(QMdiSubWindow):
    _binding : DocBinding | None

    @checked
    def __init__(
        self    : Self,
        parent  : QWidget    | None = None,
        binding : DocBinding | None = None,

    ) -> None:
        super().__init__(parent)
        # A window that is only hidden still counts as open
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._binding = binding

    def closeEvent(self : Self, closeEvent : QCloseEvent | None) -> None:  # noqa: N803
        if closeEvent is None:
            logger().warning("No event")
            return
        # ensure binding is valid
        if (binding := self.docBinding()) is None:
            closeEvent.accept()
            return
        # an unfinished move or placement is not part of the document
        from ..graphics.views.diagram import DiagramView
        if isinstance(view := self.widget(), DiagramView):
            view.endInteraction()
        # get doc
        doc = binding.doc
        # allow doc to prompt for commit/discard, and veto if necessary
        if not doc.mayCloseSubWindow(self):
            closeEvent.ignore()
            return
        # allow doc to clean up (after accepted, before destruction)
        doc.onSubWindowClosed(self)
        # done: it is deleted later, but is no longer one of the open windows
        from .mdi_area import MdiArea
        mdi_area = self.mdiArea()
        super().closeEvent(closeEvent)
        if isinstance(mdi_area, MdiArea):
            mdi_area.forgetSubWindow(self)

    def docBinding(self : Self) -> DocBinding | None:
        return self._binding
