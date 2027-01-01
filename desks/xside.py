"""The few things that need a direct word with the X server: shortcuts, hiding a window from sight,
pressing Ctrl+W.
A program of its own, because GTK ends the whole program when somebody else's request goes wrong. It
takes orders line by line:
    grab NAME MODIFIERS KEY     hide WINDOW     show WINDOW     tab
and says "press NAME", "grabbed NAME" or "taken NAME". When its input ends, however that happens,
every hidden window is shown again."""

import ctypes
import os
import select
import sys

L = ctypes.c_ulong
x = ctypes.CDLL("libX11.so.6")
for name, back, *takes in (
    ("XOpenDisplay", ctypes.c_void_p, ctypes.c_char_p),
    ("XDefaultRootWindow", L, ctypes.c_void_p),
    ("XInternAtom", L, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int),
    ("XStringToKeysym", L, ctypes.c_char_p),
    ("XKeysymToKeycode", ctypes.c_ubyte, ctypes.c_void_p, L),
    ("XConnectionNumber", ctypes.c_int, ctypes.c_void_p),
    ("XPending", ctypes.c_int, ctypes.c_void_p),
    ("XNextEvent", ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p),
    ("XSync", ctypes.c_int, ctypes.c_void_p, ctypes.c_int),
    (
        "XGrabKey",
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_uint,
        L,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
    ),
    (
        "XChangeProperty",
        ctypes.c_int,
        ctypes.c_void_p,
        L,
        L,
        L,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_int,
    ),
    ("XDeleteProperty", ctypes.c_int, ctypes.c_void_p, L, L),
):
    f = getattr(x, name)
    f.restype, f.argtypes = back, takes

wrong = [0]
Handler = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)


@Handler
def failed(_d, _e):
    wrong[0] += 1
    return 0  # the window has gone, or another program has this shortcut


class KeyEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", L),
        ("sent", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("window", L),
        ("root", L),
        ("sub", L),
        ("time", L),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("rx", ctypes.c_int),
        ("ry", ctypes.c_int),
        ("state", ctypes.c_uint),
        ("code", ctypes.c_uint),
        ("same", ctypes.c_int),
    ]


class Event(ctypes.Union):
    _fields_ = [("key", KeyEvent), ("room", ctypes.c_long * 24)]


def main():
    x.XSetErrorHandler(failed)
    d = x.XOpenDisplay(None)
    if not d:
        sys.exit("no X server")
    root, opacity, cardinal = (
        x.XDefaultRootWindow(d),
        x.XInternAtom(d, b"_NET_WM_WINDOW_OPACITY", 0),
        6,
    )
    grabbed, hidden, out = {}, set(), lambda s: print(s, flush=True)

    def show(w):
        hidden.discard(w)
        x.XDeleteProperty(d, w, opacity)

    def order(line):
        do, *rest = line.split()
        if do == "grab":
            name, mods, key = rest
            code = x.XKeysymToKeycode(d, x.XStringToKeysym(key.encode()))
            x.XSync(d, 0)
            before = wrong[0]
            for lock in (0, 2, 16, 18):
                # also while Caps Lock or Num Lock is on
                x.XGrabKey(d, code, int(mods) | lock, root, 0, 1, 1)
            x.XSync(d, 0)
            if not code or wrong[0] > before:
                return out(f"taken {name}")
            grabbed[code, int(mods)] = name
            out(f"grabbed {name}")
        elif do == "hide":
            hidden.add(int(rest[0]))
            x.XChangeProperty(d, int(rest[0]), opacity, cardinal, 32, 0, (L * 1)(0), 1)
        elif do == "show":
            show(int(rest[0]))
        elif do == "tab":
            t = ctypes.CDLL("libXtst.so.6")
            t.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, L]
            for k, down in ((b"Control_L", 1), (b"w", 1), (b"w", 0), (b"Control_L", 0)):
                t.XTestFakeKeyEvent(d, x.XKeysymToKeycode(d, x.XStringToKeysym(k)), down, 0)
        x.XSync(d, 0)

    try:
        rest, e = b"", Event()
        while True:
            while x.XPending(d):
                x.XNextEvent(d, ctypes.byref(e))
                if e.key.type == 2 and (e.key.code, e.key.state & 0x6D) in grabbed:
                    out("press " + grabbed[e.key.code, e.key.state & 0x6D])
            if 0 in select.select([0, x.XConnectionNumber(d)], [], [])[0]:
                got = os.read(0, 4096)
                if not got:
                    return
                *lines, rest = (rest + got).split(b"\n")
                for l in lines:
                    if l.strip():
                        order(l.decode())
    finally:
        for w in list(hidden):
            show(w)
        x.XSync(d, 0)


if __name__ == "__main__":
    import signal

    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, signal.SIG_IGN)  # it ends when its input ends
    main()
