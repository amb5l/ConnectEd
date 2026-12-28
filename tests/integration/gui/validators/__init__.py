"""GUI integration validators (fat); names negotiable."""

from .about        import validateHelpAbout
from .close        import validateUnsavedClose
from .context_menu import validateContextRotate, validateDuplicate, validateGripMenus
from .diagram      import validateDiagram
from .errors       import validateErrorRecovery
from .library      import validateLibraryMenus
from .main_window  import validateMainWindow
from .main_widgets import validateMainWidgets
from .menus        import validateMenus
from .mouse        import validateMouse
from .properties   import validateProperties
from .query        import validateQuery
from .rename       import validateRename
from .rotate       import validateGroupRotate
from .symbol_pin   import validateSymbolPin
from .unread       import validateUnreadContents
from .unsupported  import validateUnsupportedDocs
from .windows      import validateWindows

__all__ = [
    "validateContextRotate",
    "validateDiagram",
    "validateDuplicate",
    "validateErrorRecovery",
    "validateGripMenus",
    "validateGroupRotate",
    "validateHelpAbout",
    "validateLibraryMenus",
    "validateMainWindow",
    "validateMainWidgets",
    "validateMenus",
    "validateMouse",
    "validateProperties",
    "validateQuery",
    "validateRename",
    "validateSymbolPin",
    "validateUnreadContents",
    "validateUnsavedClose",
    "validateUnsupportedDocs",
    "validateWindows",
]
