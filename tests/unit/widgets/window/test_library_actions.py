"""Commands that need a diagram are off with a library window active
(review December #59)."""

import ConnectEd.widgets.window  # noqa: F401

import pytest

from types           import SimpleNamespace
from collections.abc import Iterator

from PyQt6.QtCore    import QMimeData, QPointF
from PyQt6.QtWidgets import QApplication, QGraphicsScene, QGraphicsView, QWidget

from ConnectEd.app       import ConnectEdApp, settings
from ConnectEd.core.defs import MIME_TYPE
from ConnectEd.core.doc  import DocBinding

from ConnectEd.widgets.action             import Action
from ConnectEd.widgets.library.browser    import LibraryBrowser
from ConnectEd.widgets.library.sub_window import LibrarySubWindow
from ConnectEd.widgets.window.mdi_area    import MdiArea
from ConnectEd.widgets.window.menu_bar    import actions as actions_module
from ConnectEd.widgets.window.menu_bar    import slots   as slots_module
from ConnectEd.widgets.window.sub_window  import DocSubWindow

from ConnectEd.domains.hdl.schematic.library_doc import HdlSchematicLibraryDoc

from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene
from ConnectEd.widgets.window.menu_bar.actions  import Actions
from ConnectEd.widgets.window.menu_bar.slots    import Slots


class _Window(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.area = MdiArea()

    def mdiArea(self) -> MdiArea:
        return self.area


@pytest.fixture
def window(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    monkeypatch    : pytest.MonkeyPatch
) -> Iterator[_Window]:
    window = _Window()
    monkeypatch.setattr(actions_module, "window", lambda: window)
    monkeypatch.setattr(slots_module  , "window", lambda: window)
    theme = settings().get("display/theme")
    yield window
    settings().set("display/theme", theme)
    assert qt_exceptions == []


@pytest.fixture
def actions(window : _Window) -> Iterator[Actions]:
    slots = Slots()  # a connection does not keep it
    yield Actions(slots)


def _library() -> LibrarySubWindow:
    doc = HdlSchematicLibraryDoc()
    subwindow = LibrarySubWindow(None, DocBinding(doc, doc._object))
    subwindow.setWidget(LibraryBrowser(doc._object))
    return subwindow


def _on(actions : Actions, *prefixes : str) -> set[str]:
    """The commands that are on, of those whose names start so."""
    return {
        name for name, action in vars(actions).items()
        if isinstance(action, Action) and action.isEnabled()
        and name.startswith(prefixes)
    }


def test_only_what_applies_to_a_library_is_on(actions : Actions) -> None:
    subwindow = _library()
    actions.onSubWindowActivated(subwindow)
    assert {"fileSave", "fileSaveAs", "fileClose"} <= _on(actions, "file")
    assert _on(actions, "edit", "view", "place") == {
        "viewThemeDark", "viewThemeLightMono"
    }


def test_the_last_diagram_leaves_nothing_on(actions : Actions) -> None:
    scene = DiagramScene(fresh=False)
    rect  = RectangleItem(QPointF(0, 0), QPointF(60, 40))
    scene.addItems([rect], undoable=True)
    rect.setSelected(True)
    actions._scene = scene
    actions.onCanUndoChanged(True)
    actions.onSelectionChanged()
    assert {"editUndo", "editCut", "editCopy", "editDelete"} <= _on(actions, "edit")
    scene.selectionChanged         .connect(actions.onSelectionChanged)
    scene.undo_stack.canUndoChanged.connect(actions.onCanUndoChanged)
    scene.undo_stack.canRedoChanged.connect(actions.onCanRedoChanged)
    subwindow = _library()
    actions.onSubWindowActivated(subwindow)
    assert _on(actions, "edit") == set()
    # nor does a later change to that diagram turn anything on
    rect.setSelected(False)
    rect.setSelected(True)
    assert _on(actions, "edit") == set()
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()


def test_paste_needs_a_diagram(
    actions : Actions, monkeypatch : pytest.MonkeyPatch
) -> None:
    mime = QMimeData()
    mime.setData(MIME_TYPE, b"<items/>")
    clipboard = SimpleNamespace(mimeData=lambda: mime)
    monkeypatch.setattr(QApplication, "clipboard", staticmethod(lambda: clipboard))
    actions._scene = scene = DiagramScene(fresh=False)
    actions.onClipboardDataChanged()
    assert actions.editPaste.isEnabled()
    scene.selectionChanged         .connect(actions.onSelectionChanged)
    scene.undo_stack.canUndoChanged.connect(actions.onCanUndoChanged)
    scene.undo_stack.canRedoChanged.connect(actions.onCanRedoChanged)
    subwindow = _library()
    actions.onSubWindowActivated(subwindow)
    assert not actions.editPaste.isEnabled()
    actions.onClipboardDataChanged()
    assert not actions.editPaste.isEnabled()


def test_with_no_window_nothing_can_be_saved(actions : Actions) -> None:
    actions.onSubWindowActivated(None)
    assert not {"fileSave", "fileSaveAs", "fileClose"} & _on(actions, "file")
    assert {"fileNew", "fileOpen", "fileExit"} <= _on(actions, "file")
    assert _on(actions, "edit") == set()


def test_a_window_without_a_document_cannot_be_saved(actions : Actions) -> None:
    subwindow = DocSubWindow(None, None)
    actions.onSubWindowActivated(subwindow)
    assert _on(actions, "fileSave", "fileClose") == {"fileClose"}


@pytest.mark.parametrize("name, theme", [
    ("viewThemeDark", "dark"), ("viewThemeLightMono", "light_mono")
])
def test_theme_repaints_every_view(
    window : _Window, actions : Actions, name : str, theme : str
) -> None:
    drawn : list[tuple[QGraphicsScene, str]] = []

    class Scene(QGraphicsScene):
        def drawBackground(self, painter, rect) -> None:
            drawn.append((self, settings().get("theme/background").name()))

    settings().set("display/theme", "light_mono" if theme == "dark" else "dark")
    scenes = [Scene(), Scene()]
    views  = [QGraphicsView(scene, window) for scene in scenes]
    for i, view in enumerate(views):
        view.setGeometry(0, 150 * i, 200, 100)  # clear of each other
    window.resize(300, 300)
    window.show()
    QApplication.processEvents()
    assert {scene for scene, _ in drawn} == set(scenes)
    drawn.clear()
    QApplication.processEvents()
    assert drawn == []
    getattr(actions, name).trigger()
    QApplication.processEvents()
    assert settings().get("display/theme") == theme
    background = settings().get("theme/background").name()
    for scene in scenes:
        assert (scene, background) in drawn
