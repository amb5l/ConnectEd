"""Run a scripted ConnectEd test in its own process.

``ConnectEd.scripting.run`` starts the app through ``main()``, which needs a
fresh process: one ``QApplication``, its own command line, and a clean exit.
Each script runs with settings and its log file in a temporary directory, so
a test never touches the user's preferences or writes into the repository.
Scripts run with ``--dev``, so a script that fails with unsaved changes
exits without waiting for an answer to the save prompt. ``launch.py`` keeps
its windows off the user's desktop.
"""

import subprocess

from collections.abc import Sequence
from pathlib         import Path

from launch import command, environment


def runScript(
    script   : Path,
    work_dir : Path,
    timeout  : float         = 300.0,
    args     : Sequence[str] = ("--dev",),
) -> str:
    """Run ``script`` with Python and ``args``; fail with its output if it
    exits non-zero. Returns its stdout and stderr."""
    result = subprocess.run(
        command(str(script), *args),
        cwd            = work_dir,
        env            = environment(work_dir),
        capture_output = True,
        text           = True,
        timeout        = timeout,
    )
    if result.returncode != 0:
        raise AssertionError(
            f"{script.name} exited with {result.returncode:#x}\n"
            f"--- stdout ---\n{result.stdout}\n"
            f"--- stderr ---\n{result.stderr}"
        )
    return result.stdout + result.stderr
