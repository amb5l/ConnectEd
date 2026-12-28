import ConnectEd.scripting as cs

from typing  import Self
from pathlib import Path

from integration.scripted       import runScript

from integration.gui.specs      import MAIN_WIDGETS, MENUS_STARTUP
from integration.gui.validators import (
    validateContextRotate,
    validateDiagram,
    validateDuplicate,
    validateErrorRecovery,
    validateGripMenus,
    validateGroupRotate,
    validateHelpAbout,
    validateLibraryMenus,
    validateMainWindow,
    validateMainWidgets,
    validateMenus,
    validateMouse,
    validateProperties,
    validateQuery,
    validateRename,
    validateSymbolPin,
    validateUnreadContents,
    validateUnsavedClose,
    validateUnsupportedDocs,
    validateWindows,
)


def test(app : cs.App) -> None:
    print("test started")

    assert isinstance(app, cs.App)
    assert app.cli() is False

    window = validateMainWindow(app)
    validateMainWidgets(window, MAIN_WIDGETS)
    validateMenus(window, MENUS_STARTUP)
    validateHelpAbout(window)
    validateDiagram(window)
    validateContextRotate(window)
    validateGroupRotate(window)
    validateGripMenus(window)
    validateDuplicate(window)
    validateMouse(window)
    validateProperties(window)
    validateQuery(window)
    validateLibraryMenus(window)
    validateErrorRecovery(window)
    validateUnsupportedDocs(window)
    validateSymbolPin(window)
    validateUnreadContents(window)
    validateUnsavedClose(window)
    validateWindows(window)
    validateRename(window)

    print("test finished")


class TestScriptedGUI:
    def test_scripted_gui(self : Self, tmp_path : Path) -> None:
        runScript(Path(__file__), tmp_path)


if __name__ == "__main__":
    cs.run(test, ["--nosplash"])
