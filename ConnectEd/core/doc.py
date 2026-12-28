from __future__ import annotations

from typing      import Self, Protocol, TypeVar, Generic, cast
from abc         import ABC, abstractmethod
from dataclasses import dataclass

from PyQt6.QtCore import QXmlStreamWriter, QXmlStreamReader
from PyQt6.QtGui  import QIcon

from ..app        import session

from ..core.types import MenuEntry, MenuAction
from ..core.xml   import cleanPath, saveXml, FileXmlProtocol, LoadReport

from .check import checked
from .utils import samePath

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..widgets.window.navigator        import Navigator
    from ..widgets.window.sub_window       import DocSubWindow
    from ..widgets.graphics.scenes.diagram import DiagramScene
    from .session                          import DocType


@dataclass
class NavItemSpec:
    subject  : str               | DocSubjectProtocol
    icon     : QIcon             | None = None
    tip      : str               | None = None
    children : list[NavItemSpec] | None = None


class DocSubjectProtocol(Protocol):
    def name(self : Self) -> str: ...
    def setName(self : Self, name : str) -> None: ...


T = TypeVar('T')


class Doc(ABC, Generic[T]):
    """
    Session-owned document.

    Persistence methods are used by ``Session``; ``nav*`` and ``win*`` methods
    keep ``Navigator`` / MDI document-agnostic. Concrete classes live under
    ``ConnectEd.documents`` (e.g. ``HdlSchematicDiagramDoc``).
    """

    # class attributes
    _XML_TAG : str

    # instance attributes
    _object      : T
    _path        : str
    _load_report : LoadReport | None = None  # what loading left out, if any

    @checked
    def onChanged(self : Self) -> None:
        session().onDocChanged(self)

    # --- persistence (Session) ------------------------------------------------

    @abstractmethod
    def isClean(
        self    : Self,
        subject : DocSubjectProtocol
    ) -> bool:
        """
        Clean state for save/close, navigator labels and window titles.

        Return ``True`` when there are no unsaved edits.
        ``subject=None`` → document-level; otherwise that bound row.
        """
        ...

    def isModified(self : Self) -> bool:
        """True when the document has edits that are not saved to its file."""
        return not self.isClean(cast(DocSubjectProtocol, self._object))

    @classmethod
    def tag(cls : type[Self]) -> str:
        return cls._XML_TAG

    @checked
    def path(self : Self) -> str:
        return self._path

    @checked
    def setPath(self : Self, path : str) -> None:
        path = cleanPath(path)
        if path == self._path:
            return
        self._path = path
        self.onChanged()

    @checked
    def loadReport(self : Self) -> LoadReport | None:
        """What the document's file holds that the document does not."""
        return self._load_report

    @checked
    def setLoadReport(self : Self, report : LoadReport) -> None:
        self._load_report = report

    @checked
    def saveLoses(self : Self, path : str | None = None) -> bool:
        """Whether saving to a path (by default, the document's own) would
        delete things from the file that were not read."""
        return self._load_report is not None \
            and (path is None or samePath(path, self._path))

    @abstractmethod
    def name(self : Self) -> str:
        ...

    @abstractmethod
    def setName(self : Self, name : str) -> None:
        ...

    @abstractmethod
    def toXml(self : Self, xw : QXmlStreamWriter) -> None:
        ...

    @classmethod
    @abstractmethod
    def fromXml(cls : type[Self], xr : QXmlStreamReader) -> Self:
        ...

    def scenes(self : Self) -> list[DiagramScene]:
        """The document's diagram, if it has one, and the scenes of its open
        symbol editors."""
        candidates = [self._object, *getattr(self, "_scenes", {}).values()]
        return [scene for scene in candidates if hasattr(scene, "undo_stack")]

    def endInteractions(self : Self) -> bool:
        """Cancel the interactions in progress in every view of the document.
        Returns True if there were any (see ``DiagramScene.endInteractions``)."""
        ended = [scene.endInteractions() for scene in self.scenes()]
        return any(ended)

    @checked
    def save(self : Self, path : str | None = None) -> bool:
        if not isinstance(self, FileXmlProtocol):
            return False
        if (save_path := saveXml(self, path)) is None:
            return False
        self._load_report = None  # the document now has all that its file has
        if path is not None and self.path() != save_path:
            self.setPath(save_path)
        else:
            self.onChanged()
        return True

    @classmethod
    @abstractmethod
    def load(cls : type[Self], path : str) -> Self | None:
        """Load from file; return document or ``None``."""
        ...

    # --- Navigator (tree presentation) ----------------------------------------

    @abstractmethod
    def navItemSpec(self : Self) -> NavItemSpec:
        """Child rows under L2 (containers, symbols, …)."""
        ...

    @abstractmethod
    def navLabel(
        self    : Self,
        subject : DocSubjectProtocol
    ) -> str:
        """Navigator row label; ``subject=None`` → primary subject."""
        ...

    @abstractmethod
    def navSetLabel(
        self    : Self,
        subject : DocSubjectProtocol,
        label   : str,
    ) -> bool:
        """Apply inline tree edit; call ``onChanged()`` on success."""
        ...

    @abstractmethod
    def navDisplayLabel(
        self    : Self,
        subject : DocSubjectProtocol,
    ) -> str:
        """Navigator row display label; ``subject=None`` → primary subject."""
        ...

    @abstractmethod
    def navToolTip(
        self    : Self,
        subject : DocSubjectProtocol
    ) -> str | None:
        """Row tooltip; dynamic state — not ``NavItemSpec.tip`` alone."""
        ...

    @abstractmethod
    def navContextMenu(
        self    : Self,
        subject : DocSubjectProtocol
    ) -> list[MenuEntry]:
        """Context-menu entries; Navigator builds ``QMenu``."""
        ...

    @classmethod
    def navGroupContextMenu(
        cls      : type[Self],
        nav      : Navigator,
        doc_type : DocType,
    ) -> list[MenuEntry]:
        """Navigator L1 group-row menu entries for this doc type."""
        return [
            MenuAction(f"New {doc_type.name}", lambda: nav.docNew(doc_type)),
            MenuAction("Open...", lambda: nav.fileOpen(doc_type)),
        ]

    # --- MDI (subwindows) -------------------------------------------------------

    @abstractmethod
    def showWindow(self : Self, subject : DocSubjectProtocol) -> bool:
        """
        Activate existing ``(doc, subject)`` subwindow or create one.

        Returns True for success, False for failure.
        """
        ...

    @abstractmethod
    def newWindow(self : Self, subject : DocSubjectProtocol) -> bool:
        """Always open another subwindow for the same subject (when supported)."""
        ...

    @abstractmethod
    def windowTitle(self : Self, subject : DocSubjectProtocol) -> str:
        """Subwindow / Window-menu title."""
        ...

    @abstractmethod
    def mayCloseSubWindow(self : Self, subwindow : DocSubWindow) -> bool:
        """Hook for cleanup/veto before a subwindow is closed."""
        ...

    @abstractmethod
    def onSubWindowClosed(self : Self, subwindow : DocSubWindow) -> None:
        """Hook for cleanup after a subwindow is closed."""
        ...

    # --- editor lifecycle (close / save) ----------------------------------------

    @checked
    def commit(self : Self, subwindow : DocSubWindow) -> None:
        """Persist after edits. Override when supported."""
        raise NotImplementedError(
            f"{type(self).__name__} does not support commit."
        )

    @checked
    def isPrimarySubject(self : Self, subject : DocSubjectProtocol) -> bool:
        """Whether closing this editor should close the document."""
        raise NotImplementedError(
            f"{type(self).__name__} does not support isPrimarySubject"
        )

    @checked
    def _subjectFromSubwindow(
        self      : Self,
        subwindow : DocSubWindow
    ) -> DocSubjectProtocol:
        if (binding := subwindow.docBinding()) is None:
            raise RuntimeError("Subwindow has no binding")
        if binding.doc is not self:
            raise RuntimeError(f"Subwindow has wrong document: {binding.doc} != {self}")
        return binding.subject


@dataclass
class DocBinding:
    doc     : Doc
    subject : DocSubjectProtocol
