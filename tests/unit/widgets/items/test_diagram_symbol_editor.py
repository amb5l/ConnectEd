"""Editing a symbol from inside a diagram: commit, discard and save
(review December #31), and the symbol editor's menus (#53)."""

from __future__ import annotations

import ConnectEd.widgets.window  # noqa: F401  (must precede the item modules)

import pytest

from types           import SimpleNamespace
from collections.abc import Iterator
from pathlib         import Path

from PyQt6.QtCore import QPointF, QRectF

from ConnectEd.app          import ConnectEdApp
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import Edge, EdgeLoc

from ConnectEd.widgets.menu   import PlaceMenu
from ConnectEd.widgets.window import menu_bar

from ConnectEd.domains.hdl.schematic import diagram_doc

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.rectangle  import RectangleItem
from ConnectEd.widgets.graphics.items.symbol     import SymbolDefinitionItem, \
                                                        SymbolInstanceItem
from ConnectEd.widgets.graphics.items.symbol_pin import SymbolPinItem
from ConnectEd.widgets.graphics.scenes.symbol    import SymbolScene
from ConnectEd.widgets.graphics.views.symbol     import SymbolSubWindow, SymbolView


class _Dialog:
    """The unsaved changes dialog, answered with a click on one button."""
    answer = ""

    def __init__(self, *_args : object) -> None: pass
    def exec(self) -> bool: return self.answer != "cancel"
    def commit(self) -> bool: return self.answer == "commit"
    def discard(self) -> bool: return self.answer == "discard"


class _Editor:
    """An open symbol editor with one unsaved change: a drawn rectangle."""

    def __init__(self) -> None:
        self.doc    = HdlSchematicDiagramDoc("top")
        self.symbol = SymbolDefinitionItem()
        self.symbol.setName("and2")
        self.symbol.setRect(QRectF(0.0, 0.0, 80.0, 60.0))
        pin = SymbolPinItem()
        pin.setName("a")
        pin.setParentItem(self.symbol)
        pin.setLoc(EdgeLoc(Edge.LEFT, 20.0))
        self.doc._object.addSymbols([self.symbol])
        instance = SymbolInstanceItem()
        instance.syncFromDefinition(self.symbol, inherent=True)
        self.doc._object.addItem(instance)
        self.scene = SymbolScene.forEditing(self.symbol)
        self.doc._scenes[self.symbol] = self.scene
        self.scene.addItems(
            [RectangleItem(QPointF(10, 10), QPointF(30, 30))], undoable=True
        )

    def decorations(self) -> int:
        return len(self.symbol.decorations())


@pytest.fixture
def editor(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    monkeypatch    : pytest.MonkeyPatch,
) -> Iterator[_Editor]:
    editor = _Editor()
    subwindow = object()
    area = SimpleNamespace(docSubjectSubWindows=lambda *_: [subwindow])
    monkeypatch.setattr(
        diagram_doc, "window", lambda: SimpleNamespace(mdiArea=lambda: area)
    )
    monkeypatch.setattr(diagram_doc, "UnsavedChangesDialog", _Dialog)
    monkeypatch.setattr(
        HdlSchematicDiagramDoc, "_subjectFromSubwindow", lambda *_: editor.symbol
    )
    yield editor
    releaseUndoStacks(editor.doc)
    assert qt_exceptions == []


def _close(editor : _Editor, answer : str, monkeypatch : pytest.MonkeyPatch) -> bool:
    monkeypatch.setattr(_Dialog, "answer", answer)
    may_close = HdlSchematicDiagramDoc.mayCloseSubWindow
    # the subwindow only identifies the symbol, which the fixture does
    return getattr(may_close, "__wrapped__", may_close)(editor.doc, None)


def test_commit_takes_the_edits_and_marks_the_diagram_modified(
    editor      : _Editor,
    tmp_path    : Path,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    assert _close(editor, "commit", monkeypatch) is True
    assert editor.decorations() == 1
    assert editor.doc.isClean(editor.symbol)
    del editor.doc._scenes[editor.symbol]  # the editor closes
    assert editor.doc.isModified()
    assert editor.doc.save(str(tmp_path / "top.sch.hdl.ce"))
    assert not editor.doc.isModified()


def test_discard_closes_without_the_edits(
    editor      : _Editor,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    assert _close(editor, "discard", monkeypatch) is True
    assert editor.decorations() == 0
    assert not editor.doc.isModified()


def test_cancel_keeps_the_editor_open(
    editor      : _Editor,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    assert _close(editor, "cancel", monkeypatch) is False
    assert editor.decorations() == 0
    assert editor.doc.isModified()


def test_saving_the_diagram_includes_open_symbol_edits(
    editor   : _Editor,
    tmp_path : Path,
) -> None:
    path = str(tmp_path / "top.sch.hdl.ce")
    assert editor.doc.save(path)
    assert not editor.doc.isModified()
    loaded = HdlSchematicDiagramDoc.load(path)
    assert loaded is not None
    assert len(loaded._object.getSymbols()["and2"].decorations()) == 1


def test_a_failed_save_leaves_committed_symbol_edits_unsaved(
    editor      : _Editor,
    tmp_path    : Path,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    def _boom(*_args : object) -> None:
        raise RuntimeError("simulated failure while writing")

    monkeypatch.setattr(editor.doc._object, "toXml", _boom)
    assert not editor.doc.save(str(tmp_path / "top.sch.hdl.ce"))
    assert editor.doc.isModified()


def test_an_unopened_symbol_is_not_shown_as_modified(editor : _Editor) -> None:
    """The test was inverted (review December #65)."""
    editor.scene.undo_stack.undo()
    del editor.doc._scenes[editor.symbol]
    assert editor.doc.navDisplayLabel(editor.symbol) == "and2"


def test_a_pin_has_a_context_menu_in_the_symbol_editor(
    editor      : _Editor,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    status_bar = SimpleNamespace(status=SimpleNamespace(setText=lambda _text: None))
    monkeypatch.setattr(
        "ConnectEd.widgets.graphics.views.diagram.state.base.window",
        lambda: SimpleNamespace(statusBar=lambda: status_bar),
    )
    view = SymbolView(editor.scene)
    [pin] = [i for i in editor.scene.items() if isinstance(i, SymbolPinItem)]
    assert [a.text() for a in pin.ctxMenuItems(view, QPointF())] == [
        "Dot", "Clock", "No Connect"
    ]
    view.setScene(None)


def test_the_symbol_editor_has_its_own_place_menu(
    editor      : _Editor,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    """A symbol window is a kind of diagram window, which was tested first."""
    subwindow = SymbolSubWindow()
    area = SimpleNamespace(activeSubWindow=lambda: subwindow)
    monkeypatch.setattr(
        menu_bar, "window", lambda: SimpleNamespace(mdiArea=lambda: area)
    )
    from PyQt6.QtGui import QAction
    names = ("SymbolPin", "Line", "Rectangle", "Ellipse", "Polyline", "Text")
    menu  = PlaceMenu("&Place")
    actions = {f"place{name}" : QAction(name) for name in names}
    bar   = SimpleNamespace(place_menu=menu, _actions=SimpleNamespace(**actions))
    menu_bar.MenuBar.updatePlaceMenu(bar)  # type: ignore[arg-type]
    assert list(menu.getActions()) == list(names)
