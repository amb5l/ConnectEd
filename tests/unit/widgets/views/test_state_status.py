"""The status bar text of a view state, and Cancel from an interaction's
context menu (review §7, view state machine)."""

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import pytest

from typing          import Any
from collections.abc import Callable, Iterator

from PyQt6.QtCore import QPointF

from typeguard import suppress_type_checks

from ConnectEd.app import ConnectEdApp

from ConnectEd.widgets.graphics.items.gate     import AndGateItem
from ConnectEd.widgets.graphics.items.port     import PortItem
from ConnectEd.widgets.graphics.scenes.diagram import DiagramScene
from ConnectEd.widgets.graphics.scenes.symbol  import SymbolScene

from ConnectEd.widgets.graphics.views.diagram.interaction import DiagramInteraction
from ConnectEd.widgets.graphics.views.diagram.state       import edit, idle, place, view

from ConnectEd.widgets.graphics.views.diagram.state.base import \
    DiagramViewState, statusText


@pytest.fixture
def scene(connect_ed_app : ConnectEdApp) -> Iterator[DiagramScene]:
    del connect_ed_app
    scene = DiagramScene(fresh=False)
    yield scene
    scene.undo_stack.clear()


def test_the_item_is_named_as_the_user_knows_it(scene : DiagramScene) -> None:
    template = edit.DiagramViewStateEditItemProperties.STATUS
    assert statusText(template, [AndGateItem()], scene) \
        == "And Gate Properties: specify changes"
    assert statusText(template, [PortItem()], scene) \
        == "Port Properties: specify changes"


def test_no_item_or_several_items_are_an_item(scene : DiagramScene) -> None:
    template = edit.DiagramViewStateEditItemProperties.STATUS
    assert statusText(template, [], scene) == "Item Properties: specify changes"
    assert statusText(template, [PortItem(), PortItem()], scene) \
        == "Item Properties: specify changes"


def test_the_diagram_is_named_by_its_kind(scene : DiagramScene) -> None:
    template = edit.DiagramViewStateEditDiagramProperties.STATUS
    assert statusText(template, [], scene) == "Diagram Properties: specify changes"
    symbol_scene = SymbolScene()
    try:
        assert statusText(template, [], symbol_scene) \
            == "Symbol Properties: specify changes"
    finally:
        symbol_scene.undo_stack.clear()


def test_no_state_leaves_a_placeholder_in_the_status_bar(scene : DiagramScene) -> None:
    states = [
        state
        for module in (edit, idle, place, view)
        for state in vars(module).values()
        if isinstance(state, type) and issubclass(state, DiagramViewState)
        and "STATUS" in vars(state)
    ]
    assert len(states) > 30, "the states were found"
    for state in states:
        text = statusText(state.STATUS, [], scene)
        assert "{" not in text and "}" not in text, f"{state.__name__}: {text}"


class _FakeState:
    def __init__(self, view : "_FakeView") -> None:
        self._view = view

    def go(self, state : object) -> None:
        """As DiagramViewState.go: cancel the live interaction, then switch."""
        if (interaction := self._view.interaction) is not None:
            interaction.cancel()
        self._view.interaction = None
        self._view.went.append(state)


class _FakeView:
    """Just enough of DiagramView for an interaction and its menu."""

    stateIdle = "idle"

    def __init__(self, scene : DiagramScene) -> None:
        self._scene      = scene
        self.state       = _FakeState(self)
        self.interaction : DiagramInteraction | None = None
        self.went        : list[object] = []

    def scene(self) -> DiagramScene:
        return self._scene

    def action(self, text : str, slot : Callable[[], Any]) -> tuple[str, Callable[[], Any]]:
        return (text, slot)


class _Interaction(DiagramInteraction):
    cancelled = 0

    def _cancel(self) -> None:
        self.cancelled += 1


def test_cancel_from_the_menu_returns_the_view_to_idle(scene : DiagramScene) -> None:
    fake = _FakeView(scene)
    with suppress_type_checks():
        interaction = _Interaction(fake)  # type: ignore[arg-type]
    fake.interaction = interaction
    items = dict(interaction.ctxMenuItems(QPointF()))  # type: ignore[arg-type]
    items["Cancel"]()
    assert fake.went == ["idle"], "the view is told to go back to idle"
    assert interaction.done() and interaction.cancelled == 1, "cancelled once"
    assert fake.interaction is None


def test_cancel_from_the_menu_of_a_replaced_interaction(scene : DiagramScene) -> None:
    """The menu was built for an interaction that the view no longer has."""
    fake = _FakeView(scene)
    with suppress_type_checks():
        interaction = _Interaction(fake)  # type: ignore[arg-type]
    items = dict(interaction.ctxMenuItems(QPointF()))  # type: ignore[arg-type]
    items["Cancel"]()
    assert fake.went == ["idle"]
    assert interaction.done() and interaction.cancelled == 1
