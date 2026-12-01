"""Unit tests for unbound AI chat docks (welcome state before model pick)."""

import pytest

from types import SimpleNamespace

from PyQt6.QtWidgets import QApplication

from ConnectEd.ai.session                  import AiChatSession
from ConnectEd.widgets.window.ai.chat.dock import AiChatDock


@pytest.fixture
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _dockState(profile_id : str, provider : str, model : str) -> SimpleNamespace:
    # Stand-in for AiChatDock state. Do not use AiChatDock.__new__: a QDockWidget
    # wrapper without its C++ object crashes the interpreter when collected.
    return SimpleNamespace(
        _profile_id = profile_id,
        _provider   = provider,
        _model      = model,
    )


def test_unbound_dock_title_ignores_configured_profiles(
    qapp,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    from ConnectEd.ai.profiles import AiProfile

    profiles = [
        AiProfile(
            id            = "1",
            provider      = "xai",
            api_key_name  = "$XAI_API_KEY",
            api_key_value = "",
            url           = "",
            cached_models = ["grok-3"],
        )
    ]
    monkeypatch.setattr("ConnectEd.ai.profiles.loadProfiles", lambda: profiles)

    dock = _dockState("", "", "")
    assert AiChatDock.providerLabel(dock) == "no provider"  # type: ignore[arg-type]
    assert not AiChatDock.isConnected(dock)  # type: ignore[arg-type]


def test_connected_dock_requires_profile_and_model(qapp) -> None:
    dock = _dockState("1", "xai", "grok-3")
    assert AiChatDock.isConnected(dock)  # type: ignore[arg-type]

    dock._model = ""
    assert not AiChatDock.isConnected(dock)  # type: ignore[arg-type]


def test_unbound_session_is_not_connected(
    qapp,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    from ConnectEd.ai.profiles import AiProfile

    profiles = [
        AiProfile(
            id            = "1",
            provider      = "xai",
            api_key_name  = "$XAI_API_KEY",
            api_key_value = "secret",
            url           = "",
            cached_models = ["grok-3"],
        )
    ]
    monkeypatch.setattr("ConnectEd.ai.profiles.loadProfiles", lambda: profiles)

    class FakeDock:
        def profileId(self) -> str:
            return ""

        def providerKey(self) -> str:
            return ""

        def model(self) -> str:
            return ""

    class FakeWindow:
        def aiManager(self):
            return None

    session = AiChatSession(FakeWindow(), FakeDock())  # type: ignore[arg-type]
    try:
        assert not session._isConnected()
        assert session._messages == []
    finally:
        session.shutdown()
