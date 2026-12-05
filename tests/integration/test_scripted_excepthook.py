"""An exception in a Qt slot is handled, not fatal (review §5.1 #1).

The script raises inside a timer slot. Without the exception hook, PyQt would
abort the process there. With it, the script carries on. In developer mode the
script then fails at exit, so tests cannot pass with a failing callback.
"""

import ConnectEd.scripting as cs

import pytest

from typing  import Self
from pathlib import Path

from integration.scripted import runScript

MESSAGE  = "deliberate error in a slot"
SURVIVED = "the script survived the error"


def test(app : cs.App) -> None:
    from PyQt6.QtCore import QTimer
    fired : list[bool] = []

    def failingSlot() -> None:
        fired.append(True)
        raise ValueError(MESSAGE)

    QTimer.singleShot(0, failingSlot)
    for _ in range(5):
        app.processEvents()
    assert fired == [True], "the slot did not run"
    print(SURVIVED, flush=True)


class TestScriptedExceptHook:
    def test_error_is_logged_and_the_app_continues(self : Self, tmp_path : Path) -> None:
        output = runScript(Path(__file__), tmp_path, args=())
        assert SURVIVED in output
        log = (tmp_path / "ConnectEd.log").read_text(encoding="utf-8")
        assert "Unhandled exception" in log
        assert MESSAGE in log

    def test_dev_mode_fails_the_script(self : Self, tmp_path : Path) -> None:
        with pytest.raises(AssertionError) as failure:
            runScript(Path(__file__), tmp_path, args=("--dev",))
        output = str(failure.value)
        assert SURVIVED in output, "the error stopped the script"
        assert "unhandled exception(s) in Qt callbacks" in output
        assert MESSAGE in output


if __name__ == "__main__":
    cs.run(test, ["--cli"])
