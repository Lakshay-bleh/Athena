"""The icon beside the clock, its menu, the messages and the shortcut, the way Windows wants them.
The rest is in laptop/tray.py."""

import ctypes
import os
import threading
import time
from ctypes import wintypes as w

from athena.laptop import fit
from athena.laptop import tray
from athena.windows import shortcut, surface, win

HOTKEY, TRAY, LATER = 0x0312, 0x8001, 0x8002
# what opens a window, by its number in the menu
PAGES = {2: ("panel", "settings"), 3: ("notes",), 4: ("panel", "check"), 7: ("panel", "connect")}


class NOTIFY(ctypes.Structure):
    _fields_ = [
        ("cbSize", w.DWORD),
        ("hWnd", w.HWND),
        ("uID", w.UINT),
        ("uFlags", w.UINT),
        ("uCallbackMessage", w.UINT),
        ("hIcon", w.HANDLE),
        ("szTip", w.WCHAR * 128),
        ("dwState", w.DWORD),
        ("dwStateMask", w.DWORD),
        ("szInfo", w.WCHAR * 256),
        ("uVersion", w.UINT),
        ("szInfoTitle", w.WCHAR * 64),
        ("dwInfoFlags", w.DWORD),
        ("guidItem", ctypes.c_ubyte * 16),
        ("hBalloonIcon", w.HANDLE),
    ]


notify_icon = win.ask(win.shell, "Shell_NotifyIconW", w.BOOL, w.DWORD, ctypes.POINTER(NOTIFY))
load_image = win.ask(
    win.user,
    "LoadImageW",
    w.HANDLE,
    w.HINSTANCE,
    w.LPCWSTR,
    w.UINT,
    ctypes.c_int,
    ctypes.c_int,
    w.UINT,
)
hot = win.ask(win.user, "RegisterHotKey", w.BOOL, w.HWND, ctypes.c_int, w.UINT, w.UINT)
cold = win.ask(win.user, "UnregisterHotKey", w.BOOL, w.HWND, ctypes.c_int)
add_item = win.ask(win.user, "AppendMenuW", w.BOOL, w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR)
make_menu = win.ask(win.user, "CreatePopupMenu", w.HMENU)
track = win.ask(
    win.user,
    "TrackPopupMenu",
    w.UINT,
    w.HMENU,
    w.UINT,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    w.HWND,
    win.PTR,
)


class Tray(tray.Tray):
    def __init__(self):
        self.icon = NOTIFY(cbSize=ctypes.sizeof(NOTIFY))
        self.jobs = []
        super().__init__()

    def later(self, job):
        """On the thread that has the window."""
        self.jobs.append(job)
        return win.post(self.window, LATER, 1, 0)

    def quit(self):
        win.user.PostQuitMessage(0)

    def sound(self, path):
        import winsound

        winsound.PlaySound(
            path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT
        )

    def tell(self, title, text):
        self.show(
            0x10, szInfo=text[:255], szInfoTitle=title[:63], dwInfoFlags=4, hBalloonIcon=self.big
        )

    def named(self):
        self.show(4, szTip=f"Athena  {self.keys()}")

    def show(self, flags, **what):
        n = NOTIFY.from_buffer_copy(self.icon)
        n.uFlags = flags
        for k, v in what.items():
            setattr(n, k, v)
        return notify_icon(1, ctypes.byref(n))

    def shortcuts(self):
        """Asks Windows for the keys. Another program may have them already."""
        for i, name in enumerate(tray.WAYS):
            cold(self.window, i + 1)
            keys = shortcut.read(self.settings.get(name) or (shortcut.FIRST if not i else ""))
            got = bool(keys) and bool(hot(self.window, i + 1, keys[0] | 0x4000, keys[1]))
            if not i:
                self.taken = not got

    def proc(self, h, m, a, b):
        try:
            if m == HOTKEY:
                self.press(list(tray.WAYS.values())[a - 1])
            elif m == TRAY and b in (0x0205, 0x007B):
                self.menu()
            elif m == TRAY and b in (0x0202, 0x0405):
                self.open("panel")
            elif m == LATER:
                self.jobs.pop(0)()
            elif m == self.again:
                notify_icon(0, ctypes.byref(self.icon))  # the taskbar was started afresh
            elif m in (0x0010, 0x0016):
                self.quit()
        except Exception as e:
            print("tray", repr(e), flush=True)
        return surface.def_proc(h, m, a, b)

    def menu(self):
        m = make_menu()
        for n, text in (
            (1, f"Throw\t{self.keys()}"),
            (7, "Connect a device"),
            (2, "Settings"),
            (3, "Notebooks"),
            (4, "Check"),
            (5, "Type on the phone"),
            (6, "Phone's screen"),
            (0, None),
            (9, "Quit"),
        ):
            add_item(m, 0x800 if text is None else 0, n, text)
        p = w.POINT()
        win.user.GetCursorPos(ctypes.byref(p))
        win.set_front(self.window)
        n = track(m, 0x0100 | 0x0020, p.x, p.y, 0, self.window, None)
        if n == 1:
            time.sleep(0.2)
            self.press()
        elif n in (5, 6):
            time.sleep(0.2)
            self.press(["keys"] if n == 5 else ["mirror"])
        elif n in PAGES:
            self.open(*PAGES[n])
        elif n == 9:
            win.user.PostQuitMessage(0)

    def run(self, quiet):
        self.kept = surface.Proc(self.proc)
        c = surface.WNDCLASS(proc=self.kept, instance=surface.module(None), name="Athena")
        win.user.RegisterClassW(ctypes.byref(c))
        self.window = surface.create(
            0, "Athena", "Athena", 0, 0, 0, 0, 0, None, None, surface.module(None), None
        )
        self.again = win.user.RegisterWindowMessageW("TaskbarCreated")
        ico = str(fit.HERE / "data/athena.ico")
        self.big, small = (load_image(None, ico, 1, n, n, 0x10) for n in (48, 0))
        (
            self.icon.hWnd,
            self.icon.uID,
            self.icon.uFlags,
            self.icon.uCallbackMessage,
            self.icon.hIcon,
            self.icon.szTip,
        ) = self.window, 1, 7, TRAY, small or self.big, f"Athena  {self.keys()}"
        notify_icon(0, ctypes.byref(self.icon))
        self.begin_all(quiet)
        msg = w.MSG()
        while win.user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            win.user.DispatchMessageW(ctypes.byref(msg))
        notify_icon(2, ctypes.byref(self.icon))
        self.end_all()


def main(quiet=False):
    win.sharp()
    if tray.first(quiet):
        Tray().run(quiet)
