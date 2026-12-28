"""AI tools for documents: list, create, open, save, close."""

from __future__ import annotations

import os

from typing import Any

from ...core.check import checked
from ...core.utils import samePath

from ..refs  import RefRegistry
from ..types import ToolEntry

from .utils   import aitool, confirmDestructive, toolError, toolOk
from .private import _activeDiagramView, _viewFields

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ...core.doc       import Doc
    from ...widgets.window import Window


_TOOLS : list[ToolEntry] = []


_DOC_PROP = {
    "type"        : "string",
    "description" : "Document reference from list_documents.",
}


def _docFromRef(
    registry : RefRegistry,
    ref      : str,
) -> tuple[Doc | None, str | None]:
    from ...app import session
    doc = registry.resolve(ref, kind="doc")
    # A closed document keeps its ref, but the session no longer has it.
    if doc is None or doc not in session().openDocs():
        return None, f"Unknown or closed document: {ref!r}"
    return doc, None


def _docViews(window : Window, doc : Doc) -> list[Any]:
    from ...widgets.graphics.views.diagram import DiagramView
    views : list[Any] = []
    for subwindow in window.navigator()._subwindowsForDoc(doc):
        if isinstance(view := subwindow.widget(), DiagramView):
            views.append(view)
    return views


def _docFields(
    window   : Window,
    registry : RefRegistry,
    doc      : Doc,
) -> dict[str, Any]:
    from ...app import session
    doc_type = session().docTypeForDoc(doc)
    active, _err = _activeDiagramView(window)
    report = doc.loadReport()
    return {
        "ref"      : registry.issue("doc", doc),
        "name"     : doc.name(),
        "type"     : doc_type.name if doc_type is not None else "",
        "path"     : doc.path(),
        "modified" : doc.isModified(),
        "views"    : [
            {**_viewFields(registry, view), "active" : view is active}
            for view in _docViews(window, doc)
        ],
        **({} if report is None else {"not_read" : report.text()}),
    }


@aitool(
    description = (
        "List the open documents: ref, name, type, file path (empty if "
        "never saved), whether it has unsaved changes, and its open diagram "
        "views with their refs."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {},
    },
)
@checked
def list_documents(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    from ...app import session
    return toolOk(documents = [
        _docFields(window, registry, doc)
        for doc in session().openDocs()
    ])


@aitool(
    description = (
        "Create a new, empty, untitled document and open it. Returns the "
        "document, whose diagram view becomes the active view."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            "type" : {
                "type"        : "string",
                "description" : (
                    "Document type name. Default: HDL Schematic Diagram."
                ),
            },
        },
    },
    write = True,
)
@checked
def new_document(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    from ...app import session
    type_name = arguments.get("type", "HDL Schematic Diagram")
    doc_types = {
        doc_type.name : doc_type
        for doc_type in session().docTypes()
    }
    if (doc_type := doc_types.get(type_name)) is None:
        return toolError(f"type must be one of: {', '.join(doc_types)}")
    # docNew shows a message box for these; a tool call must not block on one.
    if doc_type.unsupported is not None:
        return toolError(doc_type.unsupported)
    before = session().openDocs()
    window.navigator().docNew(doc_type)
    created = [doc for doc in session().openDocs() if doc not in before]
    if not created:
        return toolError("No document was created")
    return toolOk(**_docFields(window, registry, created[0]))


@aitool(
    description = (
        "Open a document file. Returns the document. If the file is "
        "already open, its window is brought forward. not_read, if present, "
        "says what the file holds that could not be read; saving over the "
        "file would delete that."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            "path" : {
                "type"        : "string",
                "description" : "Absolute path of the file.",
            },
        },
        "required"   : ["path"],
    },
    write = True,
)
@checked
def open_document(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    path = arguments["path"]
    if not os.path.isabs(path):
        return toolError("path must be absolute")
    if not os.path.isfile(path):
        return toolError(f"No such file: {path}")
    # report=False: a failure comes back here, not in a message box.
    doc = window.navigator().docLoad(path, report=False)
    if doc is None:
        return toolError(f"Could not open {path}. See the log for details.")
    return toolOk(**_docFields(window, registry, doc))


_LOSS_DECLINED = "The user declined. Give another path to keep the original file."


def _confirmLoss(window : Window, doc : Doc) -> bool:
    """Ask before saving over a file that holds things that were not read."""
    report = doc.loadReport()
    return report is None or confirmDestructive(
        window,
        f"An AI agent wants to save '{doc.name()}' over its file:\n\n"
        f"{doc.path()}\n\n{report.text()} Saving deletes what was not read.",
    )


@aitool(
    description = (
        "Save a document to its file, or to a new path. A document that "
        "was never saved needs a path. Overwriting an existing file with a "
        "new path asks the user first, and so does saving over a file that "
        "was not fully read (see open_document)."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            "document" : _DOC_PROP,
            "path"     : {
                "type"        : "string",
                "description" : (
                    "Absolute path to save to (Save As). Omit to save to "
                    "the document's own file."
                ),
            },
        },
        "required"   : ["document"],
    },
    write       = True,
    destructive = True,
)
@checked
def save_document(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    from ...app import session
    doc, err = _docFromRef(registry, arguments["document"])
    if doc is None:
        return toolError(err or "Invalid document")
    path = arguments.get("path")
    if path is None:
        if not doc.path():
            return toolError("The document has never been saved; give a path")
        if doc.saveLoses() and not _confirmLoss(window, doc):
            return toolError(_LOSS_DECLINED)
        saved = session().save(doc, lossy=True)
    else:
        if not os.path.isabs(path):
            return toolError("path must be absolute")
        if not os.path.isdir(os.path.dirname(path)):
            return toolError(f"No such folder: {os.path.dirname(path)}")
        if (other := session().otherDocForPath(doc, path)) is not None:
            return toolError(
                f"That file is open as another document, '{other.name()}'. "
                "Close it first, or give another path."
            )
        if os.path.exists(path) and not samePath(doc.path(), path) and not confirmDestructive(
            window,
            f"An AI agent wants to save '{doc.name()}' over the existing "
            f"file:\n\n{path}",
        ):
            return toolError("The user declined")
        if doc.saveLoses(path) and not _confirmLoss(window, doc):
            return toolError(_LOSS_DECLINED)
        saved = session().saveAs(doc, path, lossy=True)
    if not saved:
        return toolError("The document could not be saved. See the log.")
    return toolOk(**_docFields(window, registry, doc))


@aitool(
    description = (
        "Close a document and its views. A document with unsaved changes "
        "is not closed unless discard is true; discarding asks the user "
        "first. Save it with save_document to keep the changes."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            "document" : _DOC_PROP,
            "discard"  : {
                "type"        : "boolean",
                "description" : "Discard unsaved changes. Default: false.",
            },
        },
        "required"   : ["document"],
    },
    write       = True,
    destructive = True,
)
@checked
def close_document(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    doc, err = _docFromRef(registry, arguments["document"])
    if doc is None:
        return toolError(err or "Invalid document")
    if doc.isModified():
        if not arguments.get("discard", False):
            return toolError(
                "The document has unsaved changes. Save it, or pass "
                "discard=true to lose them."
            )
        if not confirmDestructive(
            window,
            f"An AI agent wants to close '{doc.name()}' and discard its "
            "unsaved changes.",
        ):
            return toolError("The user declined")
    if not window.navigator().docClose(doc, discard=True):
        return toolError("The document was not closed")
    return toolOk(closed = True)


@aitool(
    description = (
        "Make a diagram view the active one, bringing its window forward. "
        "Returns the view."
    ),
    parameters  = {
        "type"       : "object",
        "properties" : {
            "view" : {
                "type"        : "string",
                "description" : "Diagram view reference.",
            },
        },
        "required"   : ["view"],
    },
    ui = True,
)
@checked
def activate_view(
    window    : Window,
    registry  : RefRegistry,
    arguments : dict[str, Any],
) -> str:
    view = registry.resolve(arguments["view"], kind="view")
    if view is None:
        return toolError(f"Unknown or stale view: {arguments['view']!r}")
    mdi_area = window.mdiArea()
    for subwindow in mdi_area.subWindowList():
        if subwindow.widget() is view:
            mdi_area.setActiveSubWindow(subwindow)
            return toolOk(**_viewFields(registry, view))
    return toolError("The view is no longer open")
