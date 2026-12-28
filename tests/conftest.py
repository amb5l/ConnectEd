"""Pytest setup shared by all tests.

- ``tests/`` is on ``sys.path`` so ``integration.*`` and helpers import.
- Settings go to a temporary directory, never the user's real store. Scripted
  integration tests inherit this through the environment of their subprocess.
- One ``ConnectEdApp`` exists for the whole session. Qt allows a single
  application object per process, so fixtures must reuse this one rather
  than create their own. It draws nothing on the screen, unless
  ``CONNECTED_TEST_SHOW=1`` is set.
"""

import os
import shutil
import sys
import tempfile
import pytest

from pathlib import Path

_tests_dir = Path(__file__).resolve().parent
if str(_tests_dir) not in sys.path:
    sys.path.insert(0, str(_tests_dir))

# Before any ConnectEd import, so nothing can read the real store first.
from launch                  import showWindows       # noqa: E402
from ConnectEd.core.settings import SETTINGS_DIR_ENV  # noqa: E402

_settings_dir = tempfile.mkdtemp(prefix="connected-test-settings-")
os.environ[SETTINGS_DIR_ENV] = _settings_dir


def pytest_unconfigure(config : pytest.Config) -> None:
    shutil.rmtree(_settings_dir, ignore_errors=True)


@pytest.fixture(scope="session", autouse=True)
def _connect_ed_app_instance():
    from PyQt6.QtWidgets import QApplication

    from ConnectEd.app import ConnectEdApp

    app = QApplication.instance()
    if app is None:
        with pytest.MonkeyPatch.context() as patch:
            # Only for this process: launch.py hides the ones that tests start
            if "QT_QPA_PLATFORM" not in os.environ and not showWindows():
                patch.setenv("QT_QPA_PLATFORM", "offscreen")
            app = ConnectEdApp()
    assert isinstance(app, ConnectEdApp), "another QApplication was created first"
    yield app
