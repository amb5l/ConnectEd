# ConnectEd Tests

Run commands from the repository root with the venv interpreter
(`.venv\Scripts\python.exe` on Windows, `.venv/bin/python` elsewhere).
`pytest.ini` puts the repository root on the import path, so the package
does not need to be installed.

## Running

```bash
python -m pytest                                   # default suite (~40 s)
python -m pytest tests/unit/                       # unit tests only
python -m pytest tests/integration/                # scripted CLI/GUI tests
python -m pytest tests/unit/test_vhdl.py           # one file
python -m pytest -m slow                           # slow tests only (~11 min)
python -m pytest -m ""                             # everything
python tests/run_tests.py [pytest args]            # same as python -m pytest
```

CI (`.github/workflows/tests.yml`) runs the style checker, ruff and the
default suite on Windows.

## Slow tests

Tests marked `@pytest.mark.slow` are excluded by default (`pytest.ini`).
At present that is `tests/unit/widgets/test_text_item_geometry.py`, which
builds a 144×144 matrix of labelled polylines and checks label geometry,
an XML round trip and caption growth.

To save that matrix as a design you can open in ConnectEd:

```bash
python -m pytest -m slow tests/unit/widgets/test_text_item_geometry.py --save-dsn text_permutations.sch.hdl.ce
```

`tests/fixtures/dsn/gen_text_permutations.py` does the same.

## Isolation

- **Settings.** `tests/conftest.py` sets `CONNECTED_SETTINGS_DIR` to a
  temporary directory, so `Settings` uses an INI file there instead of the
  user's real store (the registry on Windows).
- **One application.** Qt allows a single `QApplication` per process. The
  root `conftest.py` creates one `ConnectEdApp` for the session. Fixtures
  must reuse it (`QApplication.instance()`), not create their own.
- **Widget fixture.** `tests/unit/widgets/conftest.py` provides
  `connect_ed_app`: the session app with factory settings, a test logger and
  an empty `Session` (documents need one).
- **Qt objects.** Never create a Qt object with `Cls.__new__(Cls)` to skip
  `__init__`. The wrapper has no C++ object and crashes the interpreter when
  it is garbage collected, often in a later, unrelated test. Use a plain
  stand-in object instead (see `tests/unit/ai/test_unbound_chat.py`).
- **Threads.** Shut down anything that starts a `QThread` (for example
  `AiChatSession.shutdown()`) before the test ends.

## Scripted integration tests

`tests/integration/test_scripted_cli.py` and `test_scripted_gui.py` drive
the real application through [`ConnectEd.scripting`](../ConnectEd/scripting/README.md).
`ConnectEd.scripting.run` starts the app through `main()`, which needs a fresh
process, so each test runs its own file as a subprocess
(`tests/integration/scripted.py`) with temporary settings and working
directory. To run one directly and watch it:

```powershell
$env:PYTHONPATH = ".;tests"
.venv\Scripts\python.exe tests/integration/test_scripted_gui.py
```

If a scripted test fails, `main()` shuts the app down and re-raises the
exception, so you get a normal traceback and a non-zero exit code.

The GUI test needs a real display: modal dialogs never become active on
Qt's `offscreen` platform.
