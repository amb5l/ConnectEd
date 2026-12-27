"""The real program acts on its command line (review December #67)."""

import json
import os
import subprocess
import sys
import time

import pytest

from pathlib import Path

from mcp import Client

from integration.test_mcp_app import _call, _freePort, _run

from ConnectEd.core.settings import SETTINGS_DIR_ENV

_REPO_DIR = Path(__file__).resolve().parents[2]
_TIMEOUT  = 60.0


def _start(work_dir : Path, *args : str) -> subprocess.Popen:
    env = dict(os.environ)
    env[SETTINGS_DIR_ENV] = str(work_dir)
    env["PYTHONPATH"] = os.pathsep.join([str(_REPO_DIR), env.get("PYTHONPATH", "")])
    return subprocess.Popen(
        [sys.executable, "-m", "ConnectEd.main", *args],
        env    = env,
        cwd    = work_dir,
        stdout = subprocess.DEVNULL,
        stderr = subprocess.PIPE,
        text   = True,
    )


@pytest.mark.parametrize(("args", "expected"), [
    (("--nospalsh",),                    "unrecognized arguments: --nospalsh"),
    (("--mcp", "--mcp-port", "99999"),   "'99999' is not a port number"),
])
def test_mistake_stops_with_a_message(
    args     : tuple[str, ...],
    expected : str,
    tmp_path : Path,
) -> None:
    process = _start(tmp_path, *args)
    try:
        _, err = process.communicate(timeout=_TIMEOUT)
    finally:
        process.kill()
    assert process.returncode == 2
    assert expected in err and "Traceback" not in err


@pytest.mark.parametrize("splash", [False, True])
def test_named_files_are_opened(splash : bool, tmp_path : Path) -> None:
    """Both files open, by relative path, though one between them is missing."""
    source = (_REPO_DIR / "examples/jarv/jarv_core.sch.hdl.ce").read_bytes()
    names  = ["one.sch.hdl.ce", "two.sch.hdl.ce"]
    for name in names:
        (tmp_path / name).write_bytes(source)
    port    = _freePort()
    options = ["--dev", "--mcp", "--mcp-port", str(port)]
    process = _start(
        tmp_path, names[0], *options, *([] if splash else ["--nosplash"]),
        "missing.sch.hdl.ce", names[1],
    )

    async def work(client : Client) -> None:
        deadline = time.monotonic() + _TIMEOUT
        warned   = False
        while True:
            assert time.monotonic() < deadline, "the files did not open"
            dialog = await _call(client, "get_dialog")
            if "missing.sch.hdl.ce" in json.dumps(dialog):
                warned = True
                await _call(client, "cancel_dialog")
            text = json.dumps(await _call(client, "list_documents"))
            if warned and all(name in text for name in names):
                break
            time.sleep(0.2)
        await _call(client, "quit")

    try:
        deadline = time.monotonic() + _TIMEOUT
        while not (tmp_path / "mcp-server.json").is_file():
            assert process.poll() is None, "the app exited before serving"
            assert time.monotonic() < deadline, "the app did not start serving"
            time.sleep(0.2)
        token = (tmp_path / "mcp-token").read_text(encoding="ascii").strip()
        _run(port, token, work)
        _, err = process.communicate(timeout=_TIMEOUT)
        assert process.returncode == 0, err
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
