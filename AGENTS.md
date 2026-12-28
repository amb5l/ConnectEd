# Instructions for AI agents

## Do not disturb the user's desktop

The user is probably working on this computer while you are. A ConnectEd
window that opens in front of them covers their work and takes their
keystrokes.

- Never start ConnectEd, or a script that shows its windows, directly. Start it
  through `tests/launch.py`, which gives it a desktop that is not displayed,
  and temporary settings in place of the user's own:

  ```powershell
  .venv\Scripts\python.exe tests/launch.py my_script.py
  .venv\Scripts\python.exe tests/launch.py -m ConnectEd.main --nosplash
  ```

- `pytest` already does this. In a new test, start the program as
  `tests/integration/scripted.py` does.
- Ask before you do anything that shows a window: setting
  `CONNECTED_TEST_SHOW=1`, or running the integration tests on Linux or macOS,
  where there is no hidden desktop.
- Do not write to the clipboard. It is shared with the user's desktop.

## Where to look

- [README-DEV.md](README-DEV.md): setting up the environment.
- [tests/README.md](tests/README.md): running and writing tests.
- [.cursor/rules/](.cursor/rules/): code style and formatting. After you edit
  Python, run `tools/coding_style.py` and `ruff check .`.
