"""Command line flags that are defined are acted on (review §7, dead code),
and mistakes are reported, not ignored (review December #67)."""

import sys

import pytest

from ConnectEd.core      import args

from ConnectEd.core.args import knownArgs, parseArgs


def test_version_is_printed(capsys : pytest.CaptureFixture[str]) -> None:
    before = knownArgs()
    with pytest.raises(SystemExit) as exit_:
        parseArgs(["--version"])
    assert exit_.value.code == 0
    out = capsys.readouterr().out.strip()
    assert out.startswith("ConnectEd ") and len(out.split()) >= 2
    assert knownArgs() is before, "the arguments in force are not replaced"


@pytest.fixture
def restore(monkeypatch : pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(args, "_known_args", knownArgs())  # put back afterwards


@pytest.mark.parametrize(("argv", "expected"), [
    (["--exec", "script.py"],        "--exec"),
    (["--nospalsh"],                 "--nospalsh"),
    (["a.sch", "--bogus"],           "--bogus"),
    (["--mcp-port", "99999"],        "'99999' is not a port number"),
    (["--mcp-port", "-1"],           "'-1' is not a port number"),
    (["--mcp-port", "http"],         "'http' is not a port number"),
    (["--cli", "a.sch"],             "--cli has no window"),
])
def test_mistake_is_reported(
    argv     : list[str],
    expected : str,
    capsys   : pytest.CaptureFixture[str],
) -> None:
    before = knownArgs()
    with pytest.raises(SystemExit) as exit_:
        parseArgs(argv)
    assert exit_.value.code == 2
    assert expected in capsys.readouterr().err
    assert knownArgs() is before


@pytest.mark.usefixtures("restore")
@pytest.mark.parametrize("argv", [
    ["a.sch", "b.lib", "--dev"],
    ["--dev", "a.sch", "b.lib"],
    ["a.sch", "--dev", "b.lib"],
])
def test_files_may_be_anywhere(argv : list[str]) -> None:
    parsed = parseArgs(argv)
    assert parsed.files == ["a.sch", "b.lib"] and parsed.dev


@pytest.mark.usefixtures("restore")
@pytest.mark.parametrize("port", [0, 1, 8427, 65535])
def test_good_port(port : int) -> None:
    assert parseArgs(["--mcp-port", str(port)]).mcp_port == port


@pytest.mark.usefixtures("restore")
def test_script_keeps_its_own_arguments() -> None:
    parsed = parseArgs(["in.sch", "--mine", "--dev", "--cli"], script=True)
    assert parsed.dev and parsed.cli
    assert parsed.files == [], "for the script to use, not opened"


def test_mistake_is_shown_without_a_console(monkeypatch : pytest.MonkeyPatch) -> None:
    from PyQt6.QtWidgets import QMessageBox
    shown : list[str] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: shown.append(a[2]))
    monkeypatch.setattr(sys, "stderr", None)
    with pytest.raises(SystemExit):
        parseArgs(["--bogus"])
    assert len(shown) == 1 and "--bogus" in shown[0]


def test_bad_port_in_the_settings_is_reported(monkeypatch : pytest.MonkeyPatch) -> None:
    import socket
    from types import SimpleNamespace
    import ConnectEd.ai.mcp as mcp_package
    import ConnectEd.widgets.window as window_module

    def service(_window : object, port : int) -> None:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))

    reports : list[str] = []
    monkeypatch.setattr(mcp_package, "McpService", service)
    monkeypatch.setattr(
        window_module, "settings", lambda: SimpleNamespace(get = lambda _key: 99999)
    )
    window_module.Window._startMcpService(SimpleNamespace(_reportMcp = reports.append))
    assert len(reports) == 1
    assert "not started on port 99999" in reports[0]
