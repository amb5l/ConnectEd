"""Command line flags that are defined are acted on (review §7, dead code)."""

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


def test_exec_is_gone_and_left_for_qt(monkeypatch : pytest.MonkeyPatch) -> None:
    """It was never acted on. Unknown flags are passed over, not errors."""
    monkeypatch.setattr(args, "_known_args", knownArgs())  # put back afterwards
    parsed = parseArgs(["--exec", "script.py", "--dev"])
    assert parsed.dev and not hasattr(parsed, "exec")
