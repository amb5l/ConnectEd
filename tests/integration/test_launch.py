"""Programs under test keep off the user's desktop (see tests/launch.py)."""

import os
import subprocess
import sys
import time

import pytest

from pathlib import Path

from launch import SHOW_ENV, command, environment

windows_only = pytest.mark.skipif(
    sys.platform != "win32", reason="only Windows has a hidden desktop"
)

# Prints the name of the desktop that its windows would open on.
_DESKTOP = """
import ctypes, sys
from ctypes import wintypes as w
user32 = ctypes.WinDLL("user32")
user32.GetThreadDesktop.restype = w.HANDLE
user32.GetUserObjectInformationW.argtypes = [
    w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, w.LPDWORD
]
desktop = user32.GetThreadDesktop(ctypes.windll.kernel32.GetCurrentThreadId())
name = ctypes.create_unicode_buffer(100)
user32.GetUserObjectInformationW(desktop, 2, name, ctypes.sizeof(name), None)
print(name.value)
print("to stderr", file=sys.stderr)
"""


def _run(code : str, env : dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        command("-c", code), env=env, capture_output=True, text=True, timeout=60
    )


@windows_only
def test_the_program_gets_a_desktop_of_its_own(
    tmp_path : Path, monkeypatch : pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(SHOW_ENV, raising=False)
    hidden = _run(_DESKTOP, environment(tmp_path))
    assert hidden.stdout.startswith("ConnectEd-test-"), hidden
    assert "to stderr" in hidden.stderr
    # This opens no window, so it is safe to ask for the user's desktop.
    shown = _run(_DESKTOP, environment(tmp_path) | {SHOW_ENV : "1"})
    assert shown.stdout and not shown.stdout.startswith("ConnectEd-test-"), shown


def test_the_exit_code_is_passed_on(tmp_path : Path) -> None:
    assert _run("import sys; sys.exit(7)", environment(tmp_path)).returncode == 7


@windows_only
def test_a_crash_code_is_passed_on(tmp_path : Path) -> None:
    code = "import os; os._exit(0xC0000005 - 2**32)"
    assert _run(code, environment(tmp_path)).returncode == 0xC0000005


def test_settings_are_temporary_unless_given(tmp_path : Path) -> None:
    code  = "import os; print(os.environ['CONNECTED_SETTINGS_DIR'])"
    env   = environment(tmp_path)
    given = _run(code, env).stdout.strip()
    assert given == str(tmp_path)
    del env["CONNECTED_SETTINGS_DIR"]
    made = _run(code, env).stdout.strip()
    assert "connected-test-settings-" in made
    assert not os.path.exists(made), "it was not removed afterwards"


@windows_only
def test_the_program_stops_with_the_launcher(tmp_path : Path) -> None:
    beat = tmp_path / "beat"
    code = (
        "import sys, time\n"
        "while True:\n"
        "    open(sys.argv[1], 'a').write('.')\n"
        "    time.sleep(0.05)\n"
    )
    process = subprocess.Popen(
        command("-c", code, str(beat)), env=environment(tmp_path)
    )
    try:
        deadline = time.monotonic() + 60
        while not beat.exists():
            assert time.monotonic() < deadline, "the program did not start"
            time.sleep(0.05)
    finally:
        process.kill()
        process.wait()
    time.sleep(1.0)
    size = beat.stat().st_size
    time.sleep(0.5)
    assert beat.stat().st_size == size, "the program is still running"
