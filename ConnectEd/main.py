import gc
import sys

from collections.abc import Callable

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui  import QIcon

from .app       import ConnectEdApp
from .resources import getIconPath, initResources

from .core.log        import logger, startFileLog
from .core.args       import parseArgs
from .core.excepthook import installExceptHook, uninstallExceptHook, takeUncaughtErrors
from .core.settings   import Settings
from .core.session    import Session, releaseUndoStacks
from .widgets.splash  import Splash, progress


def main(func : Callable | None = None) -> int:
    known_args = parseArgs(script = func is not None)
    startFileLog(debug = known_args.dev)
    # An exception escaping a Qt slot aborts the process with no traceback,
    # so the script's exception is held here and re-raised after shutdown.
    failure : list[BaseException] = []
    # Errors in Qt callbacks would otherwise abort the process. In developer
    # mode they are not shown; a script that leaves any behind fails below.
    installExceptHook(report = not (known_args.dev or known_args.cli))

    def _func() -> None:
        if func is None:
            raise RuntimeError("No function")
        try:
            func(app)
        except BaseException as e:
            logger.exception("script failed")
            failure.append(e)
        finally:
            if not known_args.noexit:
                w = app.window()
                if w is not None:
                    w.close()
                QTimer.singleShot(100, app.quit)

    def _openFiles() -> None:
        """Open the files named on the command line. One that cannot be
        opened is reported, and the rest are still opened."""
        if (w := app.window()) is None:
            return
        for path in known_args.files:
            w.navigator().docLoad(path)

    logger.info("started")
    app = ConnectEdApp(known_args.cli)
    app.setCli(known_args.cli)
    if not known_args.cli:
        app.setStyle("Fusion")
    if func is not None:
        if known_args.nosplash:
            app.ready.window.connect(_func)
        else:
            app.ready.splash.connect(_func)
    elif known_args.files:
        # Once the window shows: an error message must not be under the splash.
        # Queued, so that a message box does not hold up start-up.
        ready = app.ready.window if known_args.nosplash else app.ready.splash
        ready.connect(_openFiles, Qt.ConnectionType.QueuedConnection)
    splash = None
    if not (known_args.cli or known_args.nosplash):
        if (style_hints := app.styleHints()) is None:
            raise RuntimeError("No style hints")
        if (scheme := style_hints.colorScheme()) is None:
            raise RuntimeError("No color scheme")
        splash = Splash(scheme == Qt.ColorScheme.Light)
        splash.show()
    # The window import pulls in most of the UI. Load the slow pieces
    # first so the splash can move between them.
    window_cls = None
    if not known_args.cli:
        progress("Loading graphics...", 0.08)
        import ConnectEd.widgets.graphics.items.block  # noqa: F401
        progress("Loading diagram...", 0.11)
        import ConnectEd.widgets.graphics.scenes.diagram.netlist  # noqa: F401
        progress("Loading window...", 0.14)
        from .widgets.window import Window
        window_cls = Window
    app.setLogger(logger)
    progress("Loading settings...", 0.15)
    app.setSettings(Settings())
    if known_args.reset:
        app.settings().reset()
    app.settings().load()
    if known_args.dump:
        print(app.settings().dump())
    progress("Loading resources...", 0.35)
    if not known_args.cli:
        icon = QIcon(getIconPath("ConnectEd.png"))
        app.setWindowIcon(icon)
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                    "ConnectEd.Application"
                )
            except Exception:
                pass
        initResources()
    progress("Starting session...", 0.5)
    app.setSession(Session())

    # side effect imports to register document types
    progress("Registering documents...", 0.65)
    import ConnectEd.domains.hdl.schematic.diagram_doc  # noqa: F401
    import ConnectEd.domains.hdl.schematic.library_doc  # noqa: F401
    import ConnectEd.domains.hdl.schematic.design_doc   # noqa: F401
    import ConnectEd.domains.hdl.fsm.diagram_doc        # noqa: F401

    if window_cls is not None:
        progress("Creating window...", 0.8)
        window_cls()
    progress("Ready", 1.0)
    app.processEvents()
    if not (known_args.cli or known_args.nosplash) and splash is not None:
        splash.finish(app.window())
    r = 0
    if func is not None and known_args.cli:
        try:
            func(app)
        except BaseException as e:
            logger.exception("script failed")
            failure.append(e)
    elif func is None or known_args.noexit or not known_args.cli:
        r = app.exec()
    # Documents still open (Session.close does this for closed ones).
    for doc in app.session().openDocs():
        releaseUndoStacks(doc)
    app.session().releaseDocs()
    gc.collect()
    app.processEvents()
    app.settings().save()
    logger.info("finished")
    uncaught = takeUncaughtErrors()
    uninstallExceptHook()
    if failure:
        raise failure[0]
    if uncaught and func is not None and known_args.dev:
        raise RuntimeError(
            f"{len(uncaught)} unhandled exception(s) in Qt callbacks "
            "during the script (see the log)"
        ) from uncaught[0]
    return r

if __name__ == "__main__":
    r = main()
    logger.info(f"exited with code {r}")
    sys.exit(r)
