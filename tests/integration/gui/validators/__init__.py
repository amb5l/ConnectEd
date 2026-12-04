"""GUI integration validators (fat); names negotiable."""

from .about        import validateHelpAbout
from .close        import validateUnsavedClose
from .context_menu import validateContextRotate, validateGripMenus
from .diagram      import validateDiagram
from .main_window  import validateMainWindow
from .main_widgets import validateMainWidgets
from .menus        import validateMenus

__all__ = [
    "validateContextRotate",
    "validateDiagram",
    "validateGripMenus",
    "validateHelpAbout",
    "validateMainWindow",
    "validateMainWidgets",
    "validateMenus",
    "validateUnsavedClose",
]
