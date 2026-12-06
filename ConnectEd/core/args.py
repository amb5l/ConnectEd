"""Command line arguments.

``main()`` parses the real command line with ``parseArgs()``. Until then,
``knownArgs()`` returns the defaults, so importing the app (from tests, or
from a host process with its own arguments) never reads a foreign ``sys.argv``.
"""

import argparse

from importlib.metadata import PackageNotFoundError, version


def _version() -> str:
    """The installed version, or "(not installed)" when run from source
    without being installed."""
    try:
        return version("ConnectEd")
    except PackageNotFoundError:
        return "(not installed)"


parser = argparse.ArgumentParser(
    prog="ConnectEd",
    description="CONNECTion EDitor",
    epilog="See https://github.com/amb5l/ConnectEd"
    )
parser.add_argument("-c", "--cli", action="store_true", help="run in CLI mode")
parser.add_argument("--nosplash", action="store_true", help="do not show splash screen")
parser.add_argument("--reset", action="store_true", help="clear stored preferences")
parser.add_argument("--dump", action="store_true", help="dump settings")
parser.add_argument("--noexit", action="store_true", help="do not exit after script execution")
parser.add_argument("--dev", action="store_true", help="developer mode: discard unsaved changes on close without asking")
parser.add_argument("--mcp", action="store_true", help="serve the diagram tools to MCP clients on 127.0.0.1")
parser.add_argument("--mcp-port", type=int, metavar="PORT", help="port for --mcp (default: 8427)")
parser.add_argument("-v", "--version", action="version", version=f"%(prog)s {_version()}", help="print the version and exit")

_known_args : argparse.Namespace = parser.parse_known_args([])[0]


def parseArgs(argv : list[str] | None = None) -> argparse.Namespace:
    """Parse ``argv`` (default: ``sys.argv[1:]``). Unknown arguments are left for Qt."""
    global _known_args
    _known_args = parser.parse_known_args(argv)[0]
    return _known_args


def knownArgs() -> argparse.Namespace:
    """Arguments from the last ``parseArgs()``, or the defaults."""
    return _known_args
