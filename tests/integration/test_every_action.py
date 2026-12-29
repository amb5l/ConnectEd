"""Every action of every menu runs without an error (review December §2).

On a diagram, a symbol editor and a library: the menu bar, the context menus of
the diagram and of everything on it, and the navigator's menus. What an action
is supposed to do is for other tests.
"""

import ConnectEd.scripting as cs

from collections     import Counter
from collections.abc import Callable
from pathlib         import Path
from fnmatch         import fnmatchcase

from PyQt6.QtCore import QPointF

from integration.scripted import runScript

from ConnectEd.core.types import MenuAction, MenuEntry, MenuSub

from ConnectEd.widgets.menu import Menu

from integration.gui.every_action import (
    Diagram,
    Leaves,
    Library,
    Subject,
    Sweep,
    SymbolEditor,
    click,
    leaves,
    privateClipboard,
)

# What the menus offer but is not written yet, and what fails. Take an entry out
# of here when it is put right: the test fails if one of these works, as it does
# if anything else does not.
NOT_IMPLEMENTED = {
    "navigator, library's symbol > Duplicate",
    "navigator, library's symbol > Delete",
    "navigator, diagram's symbol > Duplicate",
    "navigator, diagram's symbol > Refresh",
    "navigator, diagram's symbol > Replace",
    "navigator, diagram's symbol > Delete",
    "navigator focused > Edit > Copy",
    "navigator focused > Edit > Paste",
}
KNOWN_FAILURES = {  # pattern -> its number in doc/REVIEW_OPUS_5-6.md
    "*, SymbolInstance: the menu did not open: *"     : 80,
    "*, SymbolDefinition: the menu did not open: *"   : 80,
    "*, Port > Edit: *"                               : 81,
    "*, Text > Edit: *"                               : 82,
    "*, Text > Alignment > *"                         : 82,
    "*, Text > Mirror *"                              : 82,
    "*, Text > Origin > *"                            : 82,
    "* selected > Edit > Appearance: *"               : 83,
    "*, selection > Appearance: *"                    : 83,
    "symbol editor, selection > Rotate *"             : 84,
    "navigator, library: not in the menu: New > *"    : 85,
}

# Exit ends the test. The server outlasts the action, and has tests of its own.
NOT_RUN = {"File > Exit", "AI > MCP Server"}


def _numbered(found : Leaves) -> Leaves:
    """Tell apart actions of the same name in one menu."""
    seen   : Counter[str] = Counter()
    result : Leaves       = []
    for name, action in found:
        seen[name] += 1
        result.append((f"{name} ({seen[name]})" if seen[name] > 1 else name, action))
    return result


def _each(
    sweep   : Sweep,
    subject : Subject,
    name    : str,
    menu    : Callable[[], Leaves],
    finish  : bool = True,
) -> None:
    """Run every action that a menu has enabled, opening it afresh for each."""
    subject.restore()
    try:
        names = [leaf for leaf, action in _numbered(menu()) if action.isEnabled()]
    except Exception as e:
        sweep.failures.append(f"{name}: the menu did not open: {type(e).__name__}: {e}")
        subject.restore()
        return
    for leaf in names:
        if leaf in NOT_RUN:
            continue
        subject.restore()
        action = dict(_numbered(menu()))[leaf]

        def after() -> None:
            if finish and subject.subwindows():
                sweep.finish(subject.view())
        sweep.run(f"{name} > {leaf}", action.trigger, after)
    subject.restore()


def _menuBar(window : cs.Window) -> Leaves:
    return [
        (f"{title} > {name}", action)
        for title, menu in window.menuBar().getMenus().items()
        for name, action in leaves(menu)
        if not name[:1].isdigit()  # recent files
    ]


def _entries(entries : list[MenuEntry]) -> Leaves:
    menu = Menu()
    menu.addEntries(entries)
    return leaves(menu)


def _labels(entries : list[MenuEntry], path : str = "") -> list[str]:
    """What a menu made from these entries is to offer."""
    found : list[str] = []
    for entry in entries:
        if isinstance(entry, MenuSub):
            found += _labels(entry.items, f"{path}{entry.label} > ")
        elif isinstance(entry, MenuAction):
            found.append(path + entry.label.replace("...", ""))
    return found


def _sweepDrawn(sweep : Sweep, subject : Diagram | SymbolEditor) -> None:
    name = subject.name

    def select(which : str) -> None:
        scene = subject.scene()
        scene.clearSelection()
        if which == "all selected":
            scene.editSelectAll()
        elif which != "none selected":
            subject.items()[which].setSelected(True)

    # the menu bar, with nothing, everything, and a block or pin selected
    one = "Block" if isinstance(subject, Diagram) else "SymbolDefinition.SymbolPin"
    for which in ("none selected", "all selected", one):
        def bar(which : str = which) -> Leaves:
            select(which)
            subject.view().editCopy()  # so that there is something to paste
            return _menuBar(subject.window)
        _each(sweep, subject, f"{name}, {which}", bar)

    # the context menus of the diagram, of a selection, and of each item
    _each(sweep, subject, f"{name}, empty space", lambda: subject.contextMenu(None))

    def group() -> Leaves:
        select("all selected")
        return subject.contextMenu(subject.scene().selectedItems()[0])
    _each(sweep, subject, f"{name}, selection", group)
    for item in subject.items():
        def ofItem(item : str = item) -> Leaves:
            found = subject.items()[item]
            if (grip := item.endswith("Grip")) or found.parentItem() is None:
                owner = found
                while grip and (parent := owner.parentItem()) is not None:
                    owner = parent
                owner.setSelected(True)
            return subject.contextMenu(found)
        _each(sweep, subject, f"{name}, {item}", ofItem)

    # the context menu in the middle of something, before and after a click
    subject.restore()
    select("all selected")
    started = [
        leaf for leaf, action in _menuBar(subject.window) if action.isEnabled()
        and leaf.startswith(("Place > ", "Edit > Duplicate", "Edit > Paste"))
    ]
    for leaf in started:
        for clicks in (0, 1):
            def during(leaf : str = leaf, clicks : int = clicks) -> Leaves:
                view = subject.view()
                view.editCancel()
                select(one if leaf == "Place > Block Pin" else "all selected")
                action = dict(_menuBar(subject.window))[leaf]
                # not counted as an action; its dialog is accepted
                starter = Sweep(subject.window, accept=True)
                starter.run(leaf, action.trigger, lambda: None)
                assert starter.failures == []
                for _ in range(clicks):
                    click(view, QPointF(330, 330))
                if view.state is view.stateIdle:
                    return []  # it takes no more than this
                return subject.contextMenu(None)
            _each(sweep, subject, f"{name}, during {leaf}, {clicks} clicks", during)


def _sweepNavigator(sweep : Sweep, subject : Subject) -> None:
    navigator = subject.window.navigator()

    def entries(of : Callable[[], object]) -> Callable[[], Leaves]:
        return lambda: _entries(subject.doc.navContextMenu(of()))

    kind = "library" if isinstance(subject, SymbolEditor) else subject.name
    for of, name in ((subject.doc._object, kind), (subject.symbol, f"{kind}'s symbol")):
        wanted  = subject.doc.navContextMenu(of)
        offered = [label for label, _action in _entries(wanted)]
        sweep.failures += [
            f"navigator, {name}: not in the menu: {label}"
            for label in _labels(wanted) if label not in offered
        ]
    _each(
        sweep, subject, f"navigator, {kind}",
        entries(lambda: subject.doc._object), finish=False
    )
    _each(
        sweep, subject, f"navigator, {kind}'s symbol",
        entries(lambda: subject.symbol), finish=False
    )
    for group in navigator._group_menus:
        _each(
            sweep, subject, f"navigator, group {group}",
            lambda group=group: leaves(navigator._group_menus[group]), finish=False
        )
    _each(
        sweep, subject, "navigator, empty space",
        lambda: leaves(navigator._menu), finish=False
    )

    def focused() -> Leaves:
        """Copy and Paste go to whatever has the keyboard."""
        if isinstance(subject, Diagram | SymbolEditor):
            subject.scene().editSelectAll()
            subject.view().editCopy()
        navigator.setFocus()
        return [
            (name, action) for name, action in _menuBar(subject.window)
            if name in ("Edit > Copy", "Edit > Paste")
        ]
    _each(sweep, subject, "navigator focused", focused, finish=False)


def test(app : cs.App) -> None:
    window = app.window()
    assert window is not None
    assert window.navigator().docCloseAll()
    failures      : list[str] = []
    unimplemented : set[str]  = set()
    with privateClipboard(window):
        for accept in (False, True):
            sweep = Sweep(window, accept)
            for cls in (Diagram, SymbolEditor, Library):
                subject = cls(window)
                if isinstance(subject, Diagram | SymbolEditor):
                    _sweepDrawn(sweep, subject)
                else:
                    _each(
                        sweep, subject, subject.name,
                        lambda: _menuBar(window), finish=False
                    )
                _sweepNavigator(sweep, subject)
                subject.close()
            print(f"{sweep.count} actions, dialogs {'accepted' if accept else 'cancelled'}")
            failures += [
                f"{failure} (dialogs {'accepted' if accept else 'cancelled'})"
                for failure in sweep.failures
            ]
            unimplemented |= sweep.unimplemented
    new = [
        failure for failure in failures
        if not any(fnmatchcase(failure, pattern) for pattern in KNOWN_FAILURES)
    ]
    assert new == [], "\n".join(new)
    fixed = [
        pattern for pattern in KNOWN_FAILURES
        if not any(fnmatchcase(failure, pattern) for failure in failures)
    ]
    assert fixed == [], f"take these out of KNOWN_FAILURES: {fixed}"
    assert unimplemented == NOT_IMPLEMENTED, unimplemented ^ NOT_IMPLEMENTED


class TestEveryAction:
    def test_every_action(self, tmp_path : Path) -> None:
        output = runScript(Path(__file__), tmp_path)
        assert "actions, dialogs accepted" in output


if __name__ == "__main__":
    cs.run(test, ["--nosplash"])
