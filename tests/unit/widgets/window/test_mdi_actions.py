"""The Window menu's actions for subwindows do not pile up (review §7)."""

import ConnectEd.widgets.window  # noqa: F401

import pytest

from collections.abc import Iterator

from PyQt6.QtCore    import QCoreApplication, QEvent
from PyQt6.QtWidgets import QWidget
from PyQt6           import sip

from typeguard import suppress_type_checks

from ConnectEd.app      import ConnectEdApp
from ConnectEd.core.doc import DocBinding

from ConnectEd.widgets.action import Action
from ConnectEd.widgets.window import mdi_area

from ConnectEd.widgets.window.mdi_area   import MdiArea
from ConnectEd.widgets.window.sub_window import DocSubWindow


class _MenuBar:
    updates = 0

    def updateWindowMenu(self) -> None:
        self.updates += 1


class _Window(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.menu_bar = _MenuBar()

    def menuBar(self) -> _MenuBar:
        return self.menu_bar


class _Doc:
    def path(self) -> str:
        return "C:/work/top.ce"

    def windowTitle(self, subject : object) -> str:
        return f"top: {subject}"


@pytest.fixture
def window(
    connect_ed_app : ConnectEdApp,
    monkeypatch    : pytest.MonkeyPatch,
) -> Iterator[_Window]:
    del connect_ed_app
    window = _Window()
    monkeypatch.setattr(mdi_area, "window", lambda: window)
    yield window
    window.deleteLater()
    _deleteDeferred()


def _deleteDeferred() -> None:
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _open(area : MdiArea, doc : _Doc, subject : str) -> DocSubWindow:
    with suppress_type_checks():
        subwindow = DocSubWindow(None, DocBinding(doc, subject))  # type: ignore[arg-type]
        area.addSubWindow(subwindow)
    return subwindow


def _actions(area : MdiArea) -> list[Action]:
    return [
        action
        for subjects in area.subWindowActions().values()
        for actions in subjects.values()
        for action in actions
    ]


def test_each_change_replaces_the_actions(window : _Window) -> None:
    area = MdiArea()
    doc  = _Doc()
    _open(area, doc, "sheet 1")
    first = _actions(area)
    assert [action.text() for action in first] == ["top: sheet 1"]

    _open(area, doc, "sheet 2")
    _open(area, doc, "sheet 2")
    second = _actions(area)
    assert [action.text() for action in second] \
        == ["top: sheet 1", "top: sheet 2 (1)", "top: sheet 2 (2)"]
    assert window.menu_bar.updates == 3

    area.onSubWindowsChanged()
    third = _actions(area)
    _deleteDeferred()
    assert all(sip.isdeleted(action) for action in first + second), \
        "the actions that were replaced are deleted"
    assert not any(sip.isdeleted(action) for action in third)
    assert len(window.findChildren(Action)) == 3, "one per subwindow, no more"
    area.deleteLater()
