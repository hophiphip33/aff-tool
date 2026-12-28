"""A click in the Windows console must not be able to freeze the server."""

from __future__ import annotations

import subprocess
import sys

import pytest

_PROBE = """
import ctypes, sys
from ctypes import wintypes
from muse2api.startup_checks import disable_console_quick_edit
k = ctypes.WinDLL("kernel32")
k.GetStdHandle.restype = wintypes.HANDLE
k.GetConsoleMode.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
k.SetConsoleMode.argtypes = (wintypes.HANDLE, wintypes.DWORD)
h, m = k.GetStdHandle(-10), wintypes.DWORD()
assert k.SetConsoleMode(h, 0x1F7)  # QuickEdit on
disable_console_quick_edit()
assert k.GetConsoleMode(h, ctypes.byref(m))
sys.exit(10 if m.value & 0x40 else 0)
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console only")
def test_quick_edit_is_switched_off_in_a_real_console():
    hidden = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=0)
    done = subprocess.run([sys.executable, "-c", _PROBE], startupinfo=hidden, timeout=30,
                          creationflags=subprocess.CREATE_NEW_CONSOLE, check=False)
    assert done.returncode == 0


def test_no_console_is_a_no_op():
    code = "from muse2api.startup_checks import disable_console_quick_edit as d; d()"
    done = subprocess.run([sys.executable, "-c", code], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=30, check=False)
    assert done.returncode == 0, done.stderr
