import re

from typing      import Self, ClassVar, cast
from dataclasses import dataclass

from PyQt6.QtCore import QObject, pyqtSignal

from ..app  import logger

from .check import checked
from .defs  import APP_EXT
from .doc   import Doc
from .utils import cleanPath, samePath
from .xml   import loadXml


def releaseUndoStacks(doc : Doc) -> None:
    """Clear the undo stacks of a document's scenes.

    Undo commands keep item pointers. Destroying a scene whose stack still
    holds commands aborts the process, so a document's stacks are cleared
    when it is closed, while its items still exist.
    """
    for scene in doc.scenes():
        scene.undo_stack.clear()


@dataclass
class DocType:
    """A document type."""
    name        : str               # friendly document type name
    group       : str               # friendly document group name
    ext         : str               # kind.domain, e.g. ``sch.hdl`` → ``.sch.hdl.ce``
    cls         : type[Doc]         # class to instantiate
    unsupported : str | None = None  # why it cannot be created or opened yet

    @property
    def tag(self : Self) -> str:
        return self.cls.tag()

    @property
    def fileExt(self : Self) -> str:
        return f".{self.ext}{APP_EXT}"


class Session(QObject):
    """
    Application session manager. Open diagrams, libraries etc live here.
    """

    _doc_types : ClassVar[dict[str, DocType]] = {}
    _open_docs : list[Doc]

    docChanged = pyqtSignal(Doc)  # noqa N815
    docClosed  = pyqtSignal(Doc)  # noqa N815

    def __init__(self : Self):
        super().__init__()
        self._open_docs = []

    def onDocChanged(self : Self, doc : Doc) -> None:
        self.docChanged.emit(doc)

    @checked
    def new(self : Self, doc_type : DocType) -> Doc:
        """Create a new document."""
        if doc_type.unsupported is not None:
            raise NotImplementedError(doc_type.unsupported)
        # generate a unique "Untitled<number>" name
        peer_docs = [
            open_doc for open_doc in self._open_docs
            if open_doc.__class__ == doc_type.cls
        ]
        number = 1
        if peer_docs:
            for peer_doc in peer_docs:
                # regex match for "Untitled<number>"
                match = re.match(r"Untitled(\d+)", peer_doc.name())
                if match:
                    number = max(number, int(match.group(1)) + 1)
        name = f"Untitled{number}"
        doc = doc_type.cls()
        doc.setName(name)
        self._open_docs.append(doc)
        return doc

    @checked
    def load(self : Self, path : str) -> Doc | None:
        if (existing_doc := self.openDocForPath(path)) is not None:
            return existing_doc
        path = cleanPath(path)
        elements = {
            doc_type.tag : doc_type.cls
            for doc_type in self._doc_types.values()
        }
        if (doc := loadXml(path, elements)) is None:
            return None
        self._open_docs.append(cast(Doc, doc))
        return cast(Doc, doc)

    def save(self : Self, doc : Doc, lossy : bool = False) -> bool:
        """Save a document to its path. Returns False if it was not saved.

        Refused if the file holds things that were not read, which saving
        would delete, unless ``lossy``: ask the user first.
        """
        for open_doc in self._open_docs:
            if open_doc == doc:
                if doc.path() == "":
                    logger().warning(f"Document has no path: {doc}")
                    return False
                if not lossy and doc.saveLoses():
                    self._refuseLoss(doc)
                    return False
                return doc.save()
        logger().warning(f"Document not found: {doc}")
        return False

    def saveAs(
        self : Self, doc : Doc, path : str, lossy : bool = False
    ) -> bool:
        """Save a document to a path. Refused, returning False, if another
        open document has that path: each would overwrite the other. As for
        ``lossy``, see ``save``."""
        if self.otherDocForPath(doc, path) is not None:
            logger().warning(f"Not saved: {path} is open as another document")
            return False
        for open_doc in self._open_docs:
            if open_doc == doc:
                if not lossy and doc.saveLoses(path):
                    self._refuseLoss(doc)
                    return False
                return doc.save(path)
        logger().warning(f"Document not found: {doc}")
        return False

    def _refuseLoss(self : Self, doc : Doc) -> None:
        logger().error(
            f"Not saved: {doc.path()} holds things that were not read, and "
            f"saving would delete them"
        )

    def openDocs(self : Self) -> list[Doc]:
        """Open documents (a copy: closing one does not disturb iteration)."""
        return list(self._open_docs)

    def releaseDocs(self : Self) -> None:
        """Drop open documents while the application object still exists."""
        self._open_docs.clear()

    def close(self : Self, doc : Doc) -> None:
        """Close a document."""
        for open_doc in self._open_docs:
            if open_doc == doc:
                self._open_docs.remove(open_doc)
                self.docClosed.emit(doc)
                releaseUndoStacks(doc)
                return
        logger().warning(f"Document not found: {doc}")

    @classmethod
    def registerDocType(
        cls,
        doc_type : DocType,
    ) -> None:
        doc_cls = doc_type.cls
        tag = doc_cls.tag()
        if tag in cls._doc_types:
            logger().warning(
                f"Document tag {tag!r} already registered "
                f"as {cls._doc_types[tag].name!r}"
            )
            return
        cls._doc_types[tag] = doc_type

    def docTypes(self : Self) -> list[DocType]:
        """List of document types."""
        return list(self._doc_types.values())

    def docTypeForDoc(self : Self, doc : Doc) -> DocType | None:
        for doc_type in self._doc_types.values():
            if doc_type.cls == doc.__class__:
                return doc_type
        return None

    def openDocForPath(self : Self, path : str) -> Doc | None:
        """Get document for a path, if already open."""
        for open_doc in self._open_docs:
            if samePath(open_doc.path(), path):
                return open_doc
        return None

    def otherDocForPath(self : Self, doc : Doc, path : str) -> Doc | None:
        """The open document that has a path, unless it is ``doc``."""
        other = self.openDocForPath(path)
        return None if other is doc else other

    @checked
    def fileFilters(
        self     : Self,
        doc_type : DocType | None = None,
    ) -> list[str]:
        """``QFileDialog`` name filters for open."""
        if doc_type is not None:
            return [f"{doc_type.name} (*{doc_type.fileExt})"]
        filters = [f"ConnectEd Documents (*{APP_EXT})"]
        for registered in self.docTypes():
            filters.append(f"{registered.name} (*{registered.fileExt})")
        filters.append("All Files (*.*)")
        return filters
