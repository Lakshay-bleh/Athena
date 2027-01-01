"""Whether this computer is locked, asked the way each system documents it.
Linux: LockedHint of systemd-logind (org.freedesktop.login1), which GNOME, Plasma and Cinnamon set,
and GetActive of org.freedesktop.ScreenSaver. The lockers of
Sway and Hyprland tell nobody, so there a running one counts.
Windows: SessionFlags of WTSQuerySessionInformation. Mac: the session isn't on the console, or the
screen sleeps."""

import os, subprocess, sys, threading, time

LOCKERS = ("swaylock", "hyprlock", "waylock", "gtklock", "i3lock", "xsecurelock")


def said(*order):
    try:
        return subprocess.run(order, capture_output=True, text=True, timeout=3).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def linux():
    if (
        said(
            "loginctl",
            "show-session",
            os.environ.get("XDG_SESSION_ID") or "auto",
            "-p",
            "LockedHint",
            "--value",
        )
        == "yes"
    ):
        return True
    if "true" in said(
        "gdbus",
        "call",
        "--session",
        "--timeout",
        "2",
        "--dest",
        "org.freedesktop.ScreenSaver",
        "--object-path",
        "/org/freedesktop/ScreenSaver",
        "--method",
        "org.freedesktop.ScreenSaver.GetActive",
    ):
        return True
    return any(said("pgrep", "-x", "-u", str(os.getuid()), n) for n in LOCKERS)


def windows():
    import ctypes
    from ctypes import wintypes as w

    wts, buffer, size = ctypes.WinDLL("wtsapi32"), ctypes.c_void_p(), w.DWORD()
    ask = wts.WTSQuerySessionInformationW
    ask.argtypes, ask.restype = (
        [w.HANDLE, w.DWORD, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(w.DWORD)],
        w.BOOL,
    )
    wts.WTSFreeMemory.argtypes = [ctypes.c_void_p]
    if not ask(None, 0xFFFFFFFF, 25, ctypes.byref(buffer), ctypes.byref(size)):
        return False  # WTSSessionInfoEx of this very session
    try:
        # behind Level, SessionId and SessionState; 0 is WTS_SESSIONSTATE_LOCK
        return size.value >= 20 and ctypes.c_uint32.from_address(buffer.value + 16).value == 0
    finally:
        wts.WTSFreeMemory(buffer)


def mac():
    from Quartz import (
        CGDisplayIsAsleep,
        CGMainDisplayID,
        CGSessionCopyCurrentDictionary,
        kCGSessionOnConsoleKey,
    )

    d = CGSessionCopyCurrentDictionary() or {}
    # Apple doesn't document the one in the middle, so the other two stand beside it
    return (
        not d.get(kCGSessionOnConsoleKey, True)
        or bool(d.get("CGSSessionScreenIsLocked"))
        or bool(CGDisplayIsAsleep(CGMainDisplayID()))
    )


def now():
    """When nobody can say, it isn't locked."""
    system = os.environ.get("ATHENA_SYSTEM") or {"win32": "windows", "darwin": "mac"}.get(
        sys.platform, "linux"
    )
    try:
        return bool({"windows": windows, "mac": mac}.get(system, linux)())
    except Exception as e:
        print("locked?", type(e).__name__, file=sys.stderr, flush=True)
        return False


def watch(then, every=1.5, over=lambda: False):
    """Calls then() once, on a thread of its own, as soon as the computer is locked."""

    def look():
        while not over():
            if now():
                if not over():
                    then()
                return
            time.sleep(every)

    threading.Thread(target=look, daemon=True).start()
