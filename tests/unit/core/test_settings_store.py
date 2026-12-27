"""Settings persistence: merge on load, store only changes on save."""

import os
import pytest
import ConnectEd.core.settings as settings_module

from pathlib import Path

from PyQt6.QtCore import QSettings

from ConnectEd.core.settings import FACTORY_SETTINGS, SETTINGS_DIR_ENV, Settings


@pytest.fixture
def store(tmp_path : Path, monkeypatch : pytest.MonkeyPatch) -> QSettings:
    """A fresh, empty settings store for this test."""
    monkeypatch.setenv(SETTINGS_DIR_ENV, str(tmp_path))
    return settings_module._qsettings()


def _storedKeys(store : QSettings) -> set[str]:
    store.sync()
    return set(store.allKeys())


def test_load_keeps_defaults_missing_from_store(store : QSettings) -> None:
    # An older store has one value in display/zoom, and no value for 'max'
    # (as if 'max' were added in a later version).
    store.setValue("display/zoom/step", "0.5")
    store.sync()

    settings = Settings()
    settings.load()

    assert settings.get("display/zoom/step") == 0.5
    assert settings.get("display/zoom/max") == FACTORY_SETTINGS["display"]["zoom"]["max"]


def test_save_stores_only_changed_values(store : QSettings) -> None:
    settings = Settings()
    settings.set("display/zoom/step", 0.5)
    settings.save()

    assert _storedKeys(store) == {"display/zoom/step"}


def test_saved_store_does_not_mask_new_default(
    store       : QSettings,
    monkeypatch : pytest.MonkeyPatch,
) -> None:
    Settings().save()  # nothing changed: nothing stored
    assert _storedKeys(store) == set()

    # A later version ships a different default.
    monkeypatch.setitem(FACTORY_SETTINGS["display"]["zoom"], "max", 250.0)
    settings = Settings()
    settings.load()
    assert settings.get("display/zoom/max") == 250.0


def test_value_reset_to_default_is_removed(store : QSettings) -> None:
    settings = Settings()
    settings.set("display/zoom/step", 0.5)
    settings.save()
    assert "display/zoom/step" in _storedKeys(store)

    settings.set("display/zoom/step", FACTORY_SETTINGS["display"]["zoom"]["step"])
    settings.save()
    assert "display/zoom/step" not in _storedKeys(store)


def test_store_is_isolated_from_user_settings(store : QSettings) -> None:
    assert Path(store.fileName()).parent == Path(os.environ[SETTINGS_DIR_ENV])


def test_retired_chat_settings_are_deleted_on_load(store : QSettings) -> None:
    # What a version with the in-app AI chat left behind, API key included.
    store.setValue("ai/profiles_data", '[{"api_key_value": "sk-secret"}]')
    store.setValue("ai/chat_mru", "[1, 2]")
    store.setValue("ai/confirm_destructive", "False")
    store.setValue("display/zoom/step", "0.5")
    store.sync()

    settings = Settings()
    settings.load()

    assert _storedKeys(store) == {"mcp/confirm_destructive", "display/zoom/step"}
    assert "sk-secret" not in (Path(store.fileName()).read_text(encoding="utf-8"))
    # The user's choice about confirmation carries over to its new name.
    assert settings.get("mcp/confirm_destructive") is False
    assert settings.get("display/zoom/step") == 0.5


def test_newer_confirmation_setting_is_not_overwritten(store : QSettings) -> None:
    store.setValue("ai/confirm_destructive", "False")
    store.setValue("mcp/confirm_destructive", "True")
    store.sync()

    settings = Settings()
    settings.load()

    assert _storedKeys(store) == {"mcp/confirm_destructive"}
    assert settings.get("mcp/confirm_destructive") is True


def test_store_without_chat_settings_is_left_alone(store : QSettings) -> None:
    store.setValue("display/zoom/step", "0.5")
    store.sync()

    Settings().load()

    assert _storedKeys(store) == {"display/zoom/step"}


def test_a_bad_stored_value_falls_back_to_the_default(store : QSettings) -> None:
    """One bad value stopped the app starting (review December #61)."""
    store.setValue("mcp/port", "auto")
    store.setValue("display/font_size", "10.5")
    store.setValue("display/zoom/step", "0.5")
    store.sync()

    settings = Settings()
    settings.load()

    assert settings.get("mcp/port") == FACTORY_SETTINGS["mcp"]["port"]
    assert settings.get("display/font_size") == FACTORY_SETTINGS["display"]["font_size"]
    assert settings.get("display/zoom/step") == 0.5, "good values still load"
