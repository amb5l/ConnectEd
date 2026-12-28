from __future__ import annotations

from typing import Self

from PyQt6.QtWidgets import QMessageBox

from ....app         import logger, session, settings, window

from ....core.args    import knownArgs
from ....core.session import DocType
from ....core.doc     import Doc
from ....core.utils   import cleanPath

from ...dialogs.file            import FileNewDialog, FileOpenDialog, FileSaveAsDialog
from ...dialogs.unsaved_changes import UnsavedChangesDialog

from ..sub_window     import DocSubWindow


class NavigatorApiMixin:
    def docNew(self : Self, doc_type : DocType) -> None:
        """Create a new document."""
        from . import Navigator
        if not isinstance(self, Navigator): raise TypeError("Bad host")
        if doc_type.unsupported is not None:
            QMessageBox.information(window(), "Not supported", doc_type.unsupported)
            return
        doc = session().new(doc_type)
        group_item = self._group_items.get(doc_type.group, None)
        parent = self._model if group_item is None else group_item
        self._addDoc(parent, doc)

    def docNewPrompt(self : Self) -> None:
        """Create a new document."""
        from . import Navigator
        if not isinstance(self, Navigator): raise TypeError("Bad host")
        dialog = FileNewDialog(self)
        if not dialog.exec():
            return
        if (doc_type := dialog.docType()) is None:
            return
        self.docNew(doc_type)

    def docLoad(self : Self, path : str, report : bool = True) -> Doc | None:
        """Load a file and open it. Returns the document, or None on failure.

        A failure is shown to the user in a message box unless ``report`` is
        False; a caller that cannot wait for the user passes False.
        """
        from . import Navigator
        if not isinstance(self, Navigator): raise TypeError("Bad host")
        path = cleanPath(path)
        for known in session().docTypes():
            if known.unsupported is not None and path.lower().endswith(known.fileExt):
                if report:
                    QMessageBox.information(window(), "Not supported", known.unsupported)
                return None
        already_open = session().openDocForPath(path)
        if (doc := session().load(path)) is None:
            if report:
                self._warn("Open failed", f"Could not open {path}.")
            else:
                logger().error(f"Could not open {path}.")
            return None
        if doc is already_open:
            # Already in the tree: bring its window forward, or reopen it.
            doc.showWindow(doc._object)
            return doc
        settings().addMRU(doc.path())
        if (doc_type := session().docTypeForDoc(doc)) is None:
            return doc
        group_item = self._group_items.get(doc_type.group, None)
        parent = self._model if group_item is None else group_item
        self._addDoc(parent, doc, doc.path())
        if report and (unread := doc.loadReport()) is not None:
            QMessageBox.warning(
                window(),
                "Not everything was read",
                f"{doc.path()}\n\n{unread.text()}\n\nSaving over the file "
                f"would delete what was not read. Use Save As to keep it.",
            )
        return doc

    def docSave(self : Self, doc : Doc) -> None:
        """Save a document. Asks first if that would delete things from the
        file that were not read."""
        if doc.saveLoses() and not self._mayLose(doc):
            return
        if not session().save(doc, lossy=True):
            self._warn("Save failed", f"Could not save '{doc.name()}' to {doc.path()}.")

    def docSaveAs(self : Self, doc : Doc, path : str) -> None:
        """Save a document as."""
        if (other := session().otherDocForPath(doc, path)) is not None:
            QMessageBox.warning(
                window(),
                "Save failed",
                f"'{doc.name()}' was not saved. {path} is open as "
                f"'{other.name()}'.\n\nClose it first, or choose another name.",
            )
            return
        if doc.saveLoses(path) and not self._mayLose(doc):
            return
        if not session().saveAs(doc, path, lossy=True):
            self._warn("Save failed", f"Could not save '{doc.name()}' to {path}.")

    def _mayLose(self : Self, doc : Doc) -> bool:
        """Ask whether to save over a file that holds things that were not
        read. Returns True to go ahead. Save As, which keeps the file, is done
        here."""
        if (report := doc.loadReport()) is None:
            return True
        box = QMessageBox(
            QMessageBox.Icon.Warning,
            "Save over the file?",
            f"{doc.path()}\n\n{report.text()}\n\nSaving over the file "
            f"deletes what was not read. This cannot be undone.",
            parent=window(),
        )
        save_as = box.addButton("Save As...", QMessageBox.ButtonRole.AcceptRole)
        save    = box.addButton("Save Anyway", QMessageBox.ButtonRole.DestructiveRole)
        cancel  = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(save_as)
        box.setEscapeButton(cancel)
        box.exec()
        if box.clickedButton() is save_as:
            self.docSaveAsPrompt(doc)
        return box.clickedButton() is save

    def _warn(self : Self, title : str, text : str) -> None:
        logger().error(text)
        QMessageBox.warning(window(), title, f"{text}\n\nSee the log for details.")

    def docSaveAsPrompt(self : Self, doc : Doc) -> None:
        """Save a document as."""
        from . import Navigator
        if not isinstance(self, Navigator): raise TypeError("Bad host")
        if (doc_type := session().docTypeForDoc(doc)) is None:
            return
        dialog = FileSaveAsDialog(doc_type, self)
        if not dialog.exec():
            return
        path = dialog.selectedFiles()[0]
        self.docSaveAs(doc, path)

    def docClose(self : Self, doc : Doc, discard : bool = False) -> bool:
        """Close a document and its editors.

        Editors close first, so a symbol editor can commit its changes into
        the document. Then, if the document has unsaved changes, the user
        chooses Save, Discard or Cancel. With ``discard``, and in developer
        mode (``--dev``), the changes are discarded without asking. Returns
        False if the close was cancelled; the document then stays open.
        """
        from . import Navigator
        if not isinstance(self, Navigator): raise TypeError("Bad host")
        self._closeSubwindowsForDoc(doc)
        if self._subwindowsForDoc(doc):
            return False  # an editor vetoed its close
        if doc.isModified():
            if discard:
                logger().warning(f"Discarding changes to '{doc.name()}'")
            elif knownArgs().dev:
                logger().warning(f"Developer mode: discarding changes to '{doc.name()}'")
            elif not self._offerSave(doc):
                return False
        session().close(doc)
        return True

    def docCloseAll(self : Self) -> bool:
        """Close every open document. Returns False if the user cancelled."""
        return all(self.docClose(doc) for doc in session().openDocs())

    def _offerSave(self : Self, doc : Doc) -> bool:
        """Ask to save a modified document. Returns False to cancel the close."""
        dialog = UnsavedChangesDialog(
            f"'{doc.name()}' has unsaved changes.",
            window(),
            commit_label = "Save",
        )
        if not dialog.exec():
            return False  # Cancel
        if dialog.discard():
            return True
        if doc.path():
            self.docSave(doc)
        else:
            self.docSaveAsPrompt(doc)
        # still modified: the save failed, or Save As was cancelled
        return not doc.isModified()

    def fileNew(self : Self) -> None:
        """Create a new document."""
        self.docNewPrompt()

    def fileOpen(
        self     : Self,
        doc_type : DocType | None = None,
    ) -> None:
        """Open a document."""
        from . import Navigator
        if not isinstance(self, Navigator): raise TypeError("Bad host")
        dialog = FileOpenDialog(self, doc_type)
        if not dialog.exec():
            return
        files = dialog.selectedFiles()
        for file in files:
            self.docLoad(file)

    def fileSave(self : Self, subwindow : DocSubWindow) -> None:
        """Save a document."""
        from . import Navigator
        if not isinstance(self, Navigator): raise TypeError("Bad host")
        if (doc := self._docFromSubWindow(subwindow)) is None:
            return
        if doc.path():
            self.docSave(doc)
        else:
            self.docSaveAsPrompt(doc)

    def fileSaveAs(
        self      : Self,
        subwindow : DocSubWindow
    ) -> None:
        """Save a document as."""
        if (doc := self._docFromSubWindow(subwindow)) is None:
            logger().error("Subwindow has no document")
            return
        self.docSaveAsPrompt(doc)

    def fileClose(self : Self, subwindow : DocSubWindow) -> None:
        """Close an editor, or the whole document when appropriate."""
        from . import Navigator
        if not isinstance(self, Navigator): raise TypeError("Bad host")
        if (doc := self._docFromSubWindow(subwindow)) is None:
            subwindow.close()
            return
        if (binding := subwindow.docBinding()) is None:
            subwindow.close()
            return
        if doc.isPrimarySubject(binding.subject) \
                or not self._subwindowsForDoc(doc, exclude=subwindow):
            self.docClose(doc)
        else:
            subwindow.close()

    def editCopy(self : Self) -> None:
        raise NotImplementedError("Not implemented")

    def editPaste(self : Self) -> None:
        raise NotImplementedError("Not implemented")

    def _docFromSubWindow(
        self      : Self,
        subwindow : DocSubWindow
    ) -> Doc | None:
        if (doc_binding := subwindow.docBinding()) is None:
            logger().warning("Subwindow has no document binding")
            return None
        return doc_binding.doc
