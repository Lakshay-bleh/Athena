"""Where the card is drawn on Windows: see-through windows on top of everything that let every click
through. The picture is made here and given to Windows whole."""

import ctypes
from ctypes import wintypes as w

import cv2
import numpy as np

from athena.laptop import motion
from athena.laptop.drawing import MARGIN, named, pill, rounded, shadow, smaller, warp
from athena.windows import win

DENSE = 1  # how many dots of a picture there are for one of a window
Proc = ctypes.WINFUNCTYPE(win.LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class WNDCLASS(ctypes.Structure):
    _fields_ = [
        ("style", w.UINT),
        ("proc", Proc),
        ("a", ctypes.c_int),
        ("b", ctypes.c_int),
        ("instance", w.HINSTANCE),
        ("icon", w.HANDLE),
        ("cursor", w.HANDLE),
        ("brush", w.HANDLE),
        ("menu", w.LPCWSTR),
        ("name", w.LPCWSTR),
    ]


class BLEND(ctypes.Structure):
    _fields_ = [("op", w.BYTE), ("flags", w.BYTE), ("alpha", w.BYTE), ("format", w.BYTE)]


def_proc = win.ask(win.user, "DefWindowProcW", win.LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
create = win.ask(
    win.user,
    "CreateWindowExW",
    w.HWND,
    w.DWORD,
    w.LPCWSTR,
    w.LPCWSTR,
    w.DWORD,
    *[ctypes.c_int] * 4,
    w.HWND,
    w.HMENU,
    w.HINSTANCE,
    win.PTR,
)
update = win.ask(
    win.user,
    "UpdateLayeredWindow",
    w.BOOL,
    w.HWND,
    w.HDC,
    ctypes.POINTER(w.POINT),
    ctypes.POINTER(w.SIZE),
    w.HDC,
    ctypes.POINTER(w.POINT),
    w.COLORREF,
    ctypes.POINTER(BLEND),
    w.DWORD,
)
place = win.ask(win.user, "SetWindowPos", w.BOOL, w.HWND, w.HWND, *[ctypes.c_int] * 4, w.UINT)
show = win.ask(win.user, "ShowWindow", w.BOOL, w.HWND, ctypes.c_int)
module = win.ask(win.kernel, "GetModuleHandleW", w.HMODULE, w.LPCWSTR)
# kept, or Windows would call something that is gone
_proc = Proc(lambda h, m, a, b: def_proc(h, m, a, b))


def layer(name):
    """A window that nobody can click, that never takes the keyboard and isn't in the taskbar. Only
    the thread that made it may draw it."""
    c = WNDCLASS(proc=_proc, instance=module(None), name="AthenaLayer")
    win.user.RegisterClassW(ctypes.byref(c))
    return create(
        win.LAYERED | win.CLICK_THROUGH | win.TOOL | win.TOPMOST | win.NO_ACTIVATE,
        "AthenaLayer",
        name,
        0x80000000,
        0,
        0,
        1,
        1,
        None,
        None,
        module(None),
        None,
    )


class Layer:
    def __init__(self, name):
        self.window, self.b, self.on = layer(name), None, False

    def draw(self, im, x, y, alpha=255):
        """im: BGRA, already multiplied by its own alpha."""
        high, wide = im.shape[:2]
        if not self.b or self.b.pixels.shape[0] < high or self.b.pixels.shape[1] < wide:
            old = self.b.pixels.shape if self.b else (0, 0)
            if self.b:
                self.b.close()
            self.b = win.Bitmap(max(wide, old[1]), max(high, old[0]))
        self.b.pixels[:high, :wide] = im
        update(
            self.window,
            None,
            w.POINT(int(x), int(y)),
            w.SIZE(wide, high),
            self.b.dc,
            w.POINT(0, 0),
            0,
            BLEND(0, 0, int(alpha), 1),
            2,
        )
        if not self.on:
            self.on = True
            place(self.window, w.HWND(-1), 0, 0, 0, 0, 0x0053)

    def hide(self):
        if self.on:
            self.on = False
            show(self.window, 0)


class Surface:
    """Only the thread that called start() may use it."""

    def start(self):
        win.sharp()
        self.dark, self.card, self.sign_, self.names_ = (
            Layer("Athena dim"),
            Layer("Athena card"),
            Layer("Athena sign"),
            Layer("Athena names"),
        )
        self.black = np.zeros((1, 1, 4), np.uint8)
        self.black[:, :, 3] = 255
        self.msg = w.MSG()

    def pump(self):
        """Windows itself also has something to say now and then."""
        while win.user.PeekMessageW(ctypes.byref(self.msg), None, 0, 0, 1):
            win.user.DispatchMessageW(ctypes.byref(self.msg))

    def sync(self):
        win.dwm.DwmFlush()  # until the screen has shown it

    def sign(self, text, share):
        if not text:
            self.sign_.hide()
            return
        (x, y, wide, high), _ = win.screen()
        im = pill(text, share, max(1, high / 1080))
        self.sign_.draw(im, x + (wide - im.shape[1]) // 2, y + 14)

    def names(self, all=(), on=0):
        if not all:
            self.names_.hide()
            return
        x, y, wide, high = self.area
        im = named(all, on, max(1, high / 1080))
        self.names_.draw(
            im, x + (wide - im.shape[1]) // 2, y + high - im.shape[0] - round(high * 0.07)
        )

    def lift(self, im, size, area):
        self.sprites, self.soft, self.area = smaller(rounded(im)), shadow(*map(round, size)), area

    def dim(self, much):
        if much <= 2:
            self.dark.hide()
            return
        x, y, wide, high = self.area
        if not self.dark.on:
            self.dark.draw(np.repeat(np.repeat(self.black, high, 0), wide, 1), x, y, much)
            place(self.card.window, w.HWND(-1), 0, 0, 0, 0, 0x0013)
        else:
            update(self.dark.window, None, None, None, None, None, 0, BLEND(0, 0, int(much), 1), 2)

    def hide(self):
        self.card.hide()

    def end(self):
        self.sprites = None
        self.card.hide()
        self.dark.hide()

    def paint(self, sheets):
        """The last sheet is the card itself; those before it are its trail."""
        ax, ay, aw, ah = self.area
        spots = [
            np.float32(motion.corners(x, y, wide, high, tilt))
            for x, y, wide, high, tilt, _ in sheets
        ]
        every = np.concatenate(spots)
        x0, y0 = (max(a, int(v) - MARGIN) for a, v in zip((ax, ay), every.min(0)))
        x1, y1 = (min(a, int(v) + MARGIN + 12) for a, v in zip((ax + aw, ay + ah), every.max(0)))
        if x1 - x0 < 2 or y1 - y0 < 2:
            self.card.hide()
            return
        out = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
        for n, ((_, _, wide, high, _, seen), spot) in enumerate(zip(sheets, spots)):
            if seen < 0.02:
                continue
            last = n == len(sheets) - 1
            spot = spot - np.float32([x0, y0])
            if last:
                warp(out, self.soft, spot + np.float32([0, 9]), seen, MARGIN // 4)
            i = next(
                (
                    i
                    for i in reversed(range(len(self.sprites)))
                    if self.sprites[i].shape[1] >= wide * 0.95
                ),
                0,
            )
            warp(out, self.sprites[i if last else min(i + 1, len(self.sprites) - 1)], spot, seen)
        self.card.draw(out, x0, y0)
