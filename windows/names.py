"""What things are called and how they look on Windows."""

import os
import sys

THIS, SYSTEM, SHORTCUT_PLACE = "a Windows laptop", "Windows", "beside the clock"
FONT, BOLD, DRAWN = "Segoe UI", "Segoe UI Semibold", ("segoeui.ttf",)
FOLDERS, WHEEL = "explorer", 120  # what opens a folder; one step of the mouse wheel
# what Tk calls Ctrl and Alt; whether it swaps the mouse's buttons
CTRL, NOT_TEXT, SWAPPED = (
    4,
    0x20000,
    False,
)
CAMERA_HELP = "look under Settings > Privacy > Camera"
PAIR_HELP = "If Windows asks, allow Athena on private networks."


def icon(window, here):
    import tkinter

    try:
        window.iconbitmap(str(here / "windows/athena.ico"))
    except tkinter.TclError:
        pass


def output():
    import ctypes
    import msvcrt

    get = ctypes.windll.kernel32.GetStdHandle
    get.restype = ctypes.c_void_p
    try:
        return open(msvcrt.open_osfhandle(get(-11), 0), "w", buffering=1, encoding="utf-8")
    except (OSError, TypeError, OverflowError):
        return open(os.devnull, "w")


def pipes():
    """A program without a black window still has the two pipes the browser gave it."""
    import ctypes
    import msvcrt

    get = ctypes.windll.kernel32.GetStdHandle
    get.restype = ctypes.c_void_p
    for f in (sys.stdin, sys.stdout):
        if f:
            msvcrt.setmode(f.fileno(), os.O_BINARY)
    return (
        os.fdopen(
            sys.stdin.fileno()
            if sys.stdin
            else msvcrt.open_osfhandle(get(-10), os.O_RDONLY | os.O_BINARY),
            "rb",
            closefd=False,
        ),
        os.fdopen(
            sys.stdout.fileno() if sys.stdout else msvcrt.open_osfhandle(get(-11), os.O_BINARY),
            "wb",
            closefd=False,
        ),
    )
