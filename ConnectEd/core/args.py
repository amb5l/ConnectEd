"""Command line arguments.

``main()`` parses the real command line with ``parseArgs()``. Until then,
``knownArgs()`` returns the defaults, so importing the app (from tests, or
from a host process with its own arguments) never reads a foreign ``sys.argv``.
"""

import argparse
import sys

from typing             import NoReturn, Self
from importlib.metadata import PackageNotFoundError, version


def _version() -> str:
    """The installed version, or "(not installed)" when run from source
    without being installed."""
    try:
        return version("ConnectEd")
    except PackageNotFoundError:
        return "(not installed)"


class _Parser(argparse.ArgumentParser):
    def error(self : Self, message : str) -> NoReturn:
        """Say what is wrong and exit. Started without a console (pythonw),
        there is no stderr to print to, so a message box shows it."""
        if sys.stderr is None:
            from PyQt6.QtWidgets import QApplication, QMessageBox
            app = QApplication.instance() or QApplication([])
            QMessageBox.critical(None, f"{self.prog} did not start", message)
            del app
        super().error(message)


def _port(text : str) -> int:
    """A port number. 0 lets the system pick a free one."""
    try:
        port = int(text)
    except ValueError:
        port = -1
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError(
            f"{text!r} is not a port number (0 to 65535)"
        )
    return port


parser = _Parser(
    prog="ConnectEd",
    description="CONNECTion EDitor",
    epilog="See https://github.com/amb5l/ConnectEd"
    )
parser.add_argument("files", nargs="*", metavar="FILE", help="file to open")
parser.add_argument("-c", "--cli", action="store_true", help="run in CLI mode")
parser.add_argument("--nosplash", action="store_true", help="do not show splash screen")
parser.add_argument("--reset", action="store_true", help="clear stored preferences")
parser.add_argument("--dump", action="store_true", help="dump settings")
parser.add_argument("--noexit", action="store_true", help="do not exit after script execution")
parser.add_argument("--dev", action="store_true", help="developer mode: discard unsaved changes on close without asking")
parser.add_argument("--mcp", action="store_true", help="serve the diagram tools to MCP clients on 127.0.0.1")
parser.add_argument("--mcp-port", type=_port, metavar="PORT", help="port for --mcp (default: 8427)")
parser.add_argument("-v", "--version", action="version", version=f"%(prog)s {_version()}", help="print the version and exit")

_known_args : argparse.Namespace = parser.parse_known_args([])[0]


def parseArgs(
    argv   : list[str] | None = None,
    script : bool             = False,
) -> argparse.Namespace:
    """Parse ``argv`` (default: ``sys.argv[1:]``).

    An unknown option prints a message and exits. For a ``script``, which
    may have arguments of its own, unknown options and file names are left
    for the script to read from ``sys.argv``.
    """
    global _known_args
    # Intermixed: options may come before, between or after the file names.
    if script:
        parsed = parser.parse_known_intermixed_args(argv)[0]
        parsed.files = []
    else:
        parsed = parser.parse_intermixed_args(argv)
        if parsed.cli and parsed.files:
            parser.error("--cli has no window to open a file in")
    _known_args = parsed
    return _known_args


def knownArgs() -> argparse.Namespace:
    """Arguments from the last ``parseArgs()``, or the defaults."""
    return _known_args
