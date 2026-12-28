"""Start ConnectEd, or a script that uses it, without disturbing the user.

    python tests/launch.py script.py [arguments]
    python tests/launch.py -m ConnectEd.main [arguments]

Everything in the tests that starts the real program goes through here, and
so should any script written to try something out. It has three effects:

- On Windows the program gets a desktop of its own, which is not displayed.
  Its windows are real, but they never cover the user's or take the keyboard.
  Set ``CONNECTED_TEST_SHOW=1`` to see them. Other systems have no such
  desktop, so there the windows do appear.
- Settings go to a temporary directory, unless ``CONNECTED_SETTINGS_DIR`` is
  already set, so that the user's own are not touched.
- The repository and ``tests/`` are on the import path.

It waits for the program, and exits with the same code. If this process is
killed, so is the program.
"""

import ctypes
import os
import subprocess
import sys
import tempfile

from collections.abc import Sequence
from pathlib         import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_DIR  = TESTS_DIR.parent
SHOW_ENV  = "CONNECTED_TEST_SHOW"

# As ConnectEd.core.defs, which cannot be imported before the path is set
_SETTINGS_DIR_ENV = "CONNECTED_SETTINGS_DIR"


def showWindows() -> bool:
    """Whether the user has asked to see the windows of programs under test."""
    return os.environ.get(SHOW_ENV, "") not in ("", "0")


def command(*args : str) -> list[str]:
    """The command that runs Python with ``args`` through this launcher."""
    return [sys.executable, str(Path(__file__).resolve()), *args]


def environment(settings_dir : Path) -> dict[str, str]:
    """An environment for the program, with its settings in ``settings_dir``."""
    return os.environ | {
        _SETTINGS_DIR_ENV  : str(settings_dir),
        "PYTHONUNBUFFERED" : "1",
    }


def _runHidden(args : Sequence[str]) -> int:
    """Run a command on a new desktop that is not displayed."""
    if sys.platform != "win32":
        raise RuntimeError("Only Windows has separate desktops")
    from ctypes import wintypes as w

    class StartupInfo(ctypes.Structure):
        _fields_ = [
            ("cb"              , w.DWORD  ),
            ("lpReserved"      , w.LPWSTR ),
            ("lpDesktop"       , w.LPWSTR ),
            ("lpTitle"         , w.LPWSTR ),
            ("dwX"             , w.DWORD  ),
            ("dwY"             , w.DWORD  ),
            ("dwXSize"         , w.DWORD  ),
            ("dwYSize"         , w.DWORD  ),
            ("dwXCountChars"   , w.DWORD  ),
            ("dwYCountChars"   , w.DWORD  ),
            ("dwFillAttribute" , w.DWORD  ),
            ("dwFlags"         , w.DWORD  ),
            ("wShowWindow"     , w.WORD   ),
            ("cbReserved2"     , w.WORD   ),
            ("lpReserved2"     , w.LPVOID ),
            ("hStdInput"       , w.HANDLE ),
            ("hStdOutput"      , w.HANDLE ),
            ("hStdError"       , w.HANDLE ),
        ]

    class ProcessInformation(ctypes.Structure):
        _fields_ = [
            ("hProcess"    , w.HANDLE ),
            ("hThread"     , w.HANDLE ),
            ("dwProcessId" , w.DWORD  ),
            ("dwThreadId"  , w.DWORD  ),
        ]

    class JobLimits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [
            ("PerProcessUserTimeLimit" , w.LARGE_INTEGER      ),
            ("PerJobUserTimeLimit"     , w.LARGE_INTEGER      ),
            ("LimitFlags"              , w.DWORD              ),
            ("MinimumWorkingSetSize"   , ctypes.c_size_t      ),
            ("MaximumWorkingSetSize"   , ctypes.c_size_t      ),
            ("ActiveProcessLimit"      , w.DWORD              ),
            ("Affinity"                , ctypes.c_size_t      ),
            ("PriorityClass"           , w.DWORD              ),
            ("SchedulingClass"         , w.DWORD              ),
            ("IoInfo"                  , ctypes.c_uint64 * 6  ),
            ("MemoryLimits"            , ctypes.c_size_t * 4  ),
        ]

    startf_usestdhandles      = 0x00000100
    create_suspended          = 0x00000004
    handle_flag_inherit       = 0x00000001
    extended_limit_info       = 9
    kill_on_job_close         = 0x00002000
    desktop_all_access        = 0x000F01FF
    wait_timeout              = 0x00000102

    user32   = ctypes.WinDLL("user32"  , use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.CreateDesktopW.restype  = w.HANDLE
    user32.CreateDesktopW.argtypes = [
        w.LPCWSTR, w.LPCWSTR, w.LPVOID, w.DWORD, w.DWORD, w.LPVOID
    ]
    kernel32.CreateJobObjectW.restype          = w.HANDLE
    kernel32.CreateJobObjectW.argtypes         = [w.LPVOID, w.LPCWSTR]
    kernel32.SetInformationJobObject.argtypes  = [
        w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD
    ]
    kernel32.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    kernel32.GetStdHandle.restype              = w.HANDLE
    kernel32.GetStdHandle.argtypes             = [w.DWORD]
    kernel32.SetHandleInformation.argtypes     = [w.HANDLE, w.DWORD, w.DWORD]
    kernel32.CreateProcessW.argtypes           = [
        w.LPCWSTR, w.LPWSTR, w.LPVOID, w.LPVOID, w.BOOL, w.DWORD, w.LPVOID,
        w.LPCWSTR, ctypes.POINTER(StartupInfo), ctypes.POINTER(ProcessInformation),
    ]
    kernel32.ResumeThread.argtypes             = [w.HANDLE]
    kernel32.TerminateProcess.argtypes         = [w.HANDLE, w.UINT]
    kernel32.WaitForSingleObject.restype       = w.DWORD
    kernel32.WaitForSingleObject.argtypes      = [w.HANDLE, w.DWORD]
    kernel32.GetExitCodeProcess.argtypes       = [w.HANDLE, w.LPDWORD]

    def check(result : int | None) -> int:
        if not result:
            raise ctypes.WinError(ctypes.get_last_error())
        return result

    # The desktop and the job go when this process does, which closes them.
    name = f"ConnectEd-test-{os.getpid()}"
    check(user32.CreateDesktopW(name, None, None, 0, desktop_all_access, None))
    job    = check(kernel32.CreateJobObjectW(None, None))
    limits = JobLimits(LimitFlags=kill_on_job_close)
    check(kernel32.SetInformationJobObject(
        job, extended_limit_info, ctypes.byref(limits), ctypes.sizeof(limits)
    ))

    startup = StartupInfo(
        cb        = ctypes.sizeof(StartupInfo),
        lpDesktop = name,
        dwFlags   = startf_usestdhandles,
    )
    for field, number in (("hStdInput", -10), ("hStdOutput", -11), ("hStdError", -12)):
        handle = kernel32.GetStdHandle(number & 0xFFFFFFFF)
        kernel32.SetHandleInformation(handle, handle_flag_inherit, handle_flag_inherit)
        setattr(startup, field, handle)
    process = ProcessInformation()
    check(kernel32.CreateProcessW(
        None, ctypes.create_unicode_buffer(subprocess.list2cmdline(args)),
        None, None, True, create_suspended, None, None,
        ctypes.byref(startup), ctypes.byref(process)
    ))
    # Suspended until it is in the job, so that it cannot outlive this process
    if not kernel32.AssignProcessToJobObject(job, process.hProcess):
        error = ctypes.WinError(ctypes.get_last_error())
        kernel32.TerminateProcess(process.hProcess, 1)
        raise error
    kernel32.ResumeThread(process.hThread)
    # In short waits, so that Ctrl+C is noticed
    while kernel32.WaitForSingleObject(process.hProcess, 200) == wait_timeout:
        pass
    code = w.DWORD()
    check(kernel32.GetExitCodeProcess(process.hProcess, ctypes.byref(code)))
    return ctypes.c_int32(code.value).value  # sys.exit takes a signed one


def main(args : Sequence[str]) -> int:
    if not args:
        print(__doc__)
        return 2
    os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [
        str(REPO_DIR), str(TESTS_DIR), os.environ.get("PYTHONPATH")
    ]))
    program = [sys.executable, *args]
    with tempfile.TemporaryDirectory(
        prefix="connected-test-settings-", ignore_cleanup_errors=True
    ) as settings_dir:
        os.environ.setdefault(_SETTINGS_DIR_ENV, settings_dir)
        if sys.platform == "win32" and not showWindows():
            return _runHidden(program)
        return subprocess.run(program).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
