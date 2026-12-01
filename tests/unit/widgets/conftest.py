"""Pytest hooks and fixtures for widget unit tests."""

from __future__ import annotations

import logging

import pytest

from ConnectEd.app           import ConnectEdApp
from ConnectEd.core.session  import Session
from ConnectEd.core.settings import Settings


def pytest_addoption(parser : pytest.Parser) -> None:
    parser.addoption(
        "--save-dsn",
        action  = "store",
        default = None,
        metavar = "PATH",
        help    = (
            "After building the text permutation matrix, save the design to PATH "
            "(for viewing in ConnectEd; not required for CI)"
        ),
    )


@pytest.fixture
def connect_ed_app(_connect_ed_app_instance : ConnectEdApp) -> ConnectEdApp:
    """The session app with factory settings, a test logger and an empty Session."""
    app = _connect_ed_app_instance
    app.setSettings(Settings())
    app.setLogger(logging.getLogger("test"))
    app.setSession(Session())
    return app
