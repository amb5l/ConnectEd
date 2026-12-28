"""Main window shell validation."""

from ConnectEd.scripting import App, Window
from ConnectEd.core.defs import APP_NAME


def validateMainWindow(app : App) -> Window:
    window = app.window()
    assert window is not None
    assert window.isVisible()
    assert window.windowTitle() == APP_NAME
    # The default is half the screen. On a small one a sheet is then so small
    # that the grips, which keep their size, cover the items under test.
    window.resize(1600, 1000)
    return window
