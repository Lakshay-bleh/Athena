"""The few things Athena asks of the Mac itself: which window is in front, how it looks, how to put
it out of sight, close and show it, and the clipboard.
A window is known by its number. Places are in points, counted from the top left of the first
screen."""

import ctypes
import os
import subprocess
import threading
import time

import ApplicationServices as ax
import numpy as np
import objc
import Quartz as q
from AppKit import NSPasteboard, NSRunningApplication, NSScreen, NSWorkspace

# the program of our own notebook window; the newest Macs ask you before a program reads the
# clipboard
OURS, CHEAP_TO_READ = (
    "Athena",
    False,
)
away = {}  # windows that are out of sight now, and where they belong

try:
    number_of = ctypes.CDLL(
        "/System/Library/Frameworks/ApplicationServices.framework/Frameworks/HIServices.framework/HIServices"
    )._AXUIElementGetWindow
    number_of.argtypes, number_of.restype = (
        [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)],
        ctypes.c_int32,
    )
except (OSError, AttributeError):
    number_of = None


def sharp():
    pass


# ---- the list of windows


def told(h):
    """What the Mac says about one window, or {}."""
    got = q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionIncludingWindow, h) if h else None
    return next((w for w in got or () if w["kCGWindowNumber"] == h), {})


def box(w):
    b = w.get("kCGWindowBounds") or {}
    return tuple(int(b.get(k, 0)) for k in ("X", "Y", "Width", "Height"))


def ordinary(w):
    """A window of an app, not the desktop, the Dock, a menu or Athena's own drawing."""
    return w.get("kCGWindowLayer") == 0 and w.get("kCGWindowAlpha", 1) > 0 and min(box(w)[2:]) > 40


def listed():
    return [
        w
        for w in q.CGWindowListCopyWindowInfo(
            q.kCGWindowListOptionOnScreenOnly | q.kCGWindowListExcludeDesktopElements, 0
        )
        or ()
        if ordinary(w)
    ]


def windows():
    return [int(w["kCGWindowNumber"]) for w in listed()]


def front():
    """A sheet, such as "Save as", belongs to the window it hangs on."""
    all, app = listed(), NSWorkspace.sharedWorkspace().frontmostApplication()
    pid = app.processIdentifier() if app else 0
    mine = [w for w in all if w.get("kCGWindowOwnerPID") == pid]
    if mine:
        e = attribute(of_app(pid), "AXFocusedWindow")
        for _ in range(3):
            if e is None or attribute(e, "AXRole") != "AXSheet":
                break
            e = attribute(e, "AXParent")
        n = number(e) if e is not None else 0
        if n in [w["kCGWindowNumber"] for w in mine]:
            return n
    return next((int(w["kCGWindowNumber"]) for w in mine or all), None)


get_front = front


def exists(h):
    return bool(told(h))


def visible(h):
    return bool(told(h).get("kCGWindowIsOnscreen"))


def kind(h):
    return OURS if told(h).get("kCGWindowOwnerName") in ("Athena", "Python") else ""


def title(h):
    w = told(h)
    if w.get("kCGWindowName"):
        return str(w["kCGWindowName"])  # only with the permission for the screen
    e = element(h, w.get("kCGWindowOwnerPID"))
    return str(attribute(e, "AXTitle") or "") if e is not None else ""


def rect(h):
    """(x, y, width, height), also of a window that is out of sight: then where it belongs."""
    return away.get(h) or box(told(h))


def process(h):
    """(its number, the whole path of its program)."""
    pid = int(told(h).get("kCGWindowOwnerPID") or 0)
    app = pid and NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    return pid, str(app.executableURL().path()) if app and app.executableURL() else ""


def parents(pid, most=4):
    """The programs that started this one; the browser is among them."""
    try:
        said = subprocess.run(
            ["/bin/ps", "-axo", "pid=,ppid="], capture_output=True, text=True, timeout=3
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    up, out = dict(tuple(map(int, l.split())) for l in said.splitlines() if len(l.split()) == 2), []
    while (pid := up.get(pid, 0)) > 1 and len(out) < most:
        out.append(pid)
    return out


# ---- what an app says about its window


def attribute(e, name):
    if e is None:
        return None
    wrong, v = ax.AXUIElementCopyAttributeValue(e, name, None)
    return None if wrong else v


def of_app(pid):
    e = ax.AXUIElementCreateApplication(pid)
    ax.AXUIElementSetMessagingTimeout(e, 1.0)  # an app that hangs must not hold the throw
    return e


def number(e):
    if number_of is None:
        return 0
    n = ctypes.c_uint32()
    return n.value if not number_of(objc.pyobjc_id(e), ctypes.byref(n)) else 0


def spot(e):
    v = attribute(e, "AXPosition")
    if v is None:
        return None
    good, p = ax.AXValueGetValue(v, ax.kAXValueCGPointType, None)
    return (p.x, p.y) if good else None


def element(h, pid=None):
    """The window as its app knows it."""
    pid = pid or told(h).get("kCGWindowOwnerPID")
    if not pid:
        return None
    all = attribute(of_app(int(pid)), "AXWindows") or ()
    for e in all:
        if number(e) == h:
            return e
    if number_of is not None:
        return None
    x, y = box(told(h))[:2]  # this Mac doesn't tell the number, so its place has to do
    return next(
        (e for e in all if (p := spot(e)) and abs(p[0] - x) < 2 and abs(p[1] - y) < 2), None
    )


# ---- the screens and pictures


def screens():
    """[(x, y, width, height)], the main one first."""
    _, all, n = q.CGGetActiveDisplayList(16, None, None)
    return [
        tuple(int(v) for v in (r.origin.x, r.origin.y, r.size.width, r.size.height))
        for r in map(q.CGDisplayBounds, all[:n])
    ]


def screen(h=None):
    """The screen a window is on, twice, because Windows has another answer without its taskbar."""
    all = screens()
    x, y, wide, high = rect(h or front() or 0)
    mid = x + wide / 2, y + high / 2
    one = next(
        (s for s in all if s[0] <= mid[0] < s[0] + s[2] and s[1] <= mid[1] < s[1] + s[3]), all[0]
    )
    return one, one


def allowed():
    return bool(q.CGPreflightScreenCaptureAccess())


def picture(h):
    """How a window looks now, also when another one is in front of it. None when it doesn't want to
    be seen: password managers and banks ask for that."""
    w = told(h)
    if not w or w.get("kCGWindowSharingState") == 0 or not allowed():
        return None
    im = modern(h, box(w)) if new_enough() else None
    if im is None and hasattr(q, "CGWindowListCreateImage"):
        im = q.CGWindowListCreateImage(
            q.CGRectNull,
            q.kCGWindowListOptionIncludingWindow,
            h,
            q.kCGWindowImageBoundsIgnoreFraming,
        )
    return dots(im) if im is not None else None


def new_enough():
    from Foundation import NSProcessInfo

    return NSProcessInfo.processInfo().operatingSystemVersion().majorVersion >= 14


def modern(h, at):
    """The way since macOS 14. It answers later, on another thread."""
    try:
        import ScreenCaptureKit as sc
    except ImportError:
        return None
    got, done = {}, threading.Event()

    def pictured(im, wrong):
        got["im"] = im
        done.set()

    def content(all, wrong):
        one = next((w for w in all.windows() if w.windowID() == h), None) if all else None
        if one is None:
            done.set()
            return
        c, scale = (
            sc.SCStreamConfiguration.alloc().init(),
            max((s.backingScaleFactor() for s in NSScreen.screens()), default=1),
        )
        c.setWidth_(int(at[2] * scale))
        c.setHeight_(int(at[3] * scale))
        c.setShowsCursor_(False)
        c.setIgnoreShadowsSingleWindow_(True)
        sc.SCScreenshotManager.captureImageWithFilter_configuration_completionHandler_(
            sc.SCContentFilter.alloc().initWithDesktopIndependentWindow_(one), c, pictured
        )

    sc.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(
        True, True, content
    )
    done.wait(1.5)
    return got.get("im")


def dots(im):
    """A picture of the Mac as numpy knows it: BGR, the first row on top."""
    wide, high = q.CGImageGetWidth(im), q.CGImageGetHeight(im)
    if min(wide, high) < 2:
        return None
    b = bytearray(wide * high * 4)
    c = q.CGBitmapContextCreate(
        b,
        wide,
        high,
        8,
        wide * 4,
        q.CGColorSpaceCreateWithName(q.kCGColorSpaceSRGB),
        q.kCGImageAlphaPremultipliedFirst | q.kCGBitmapByteOrder32Little,
    )
    q.CGContextDrawImage(c, q.CGRectMake(0, 0, wide, high), im)
    q.CGContextFlush(c)
    out = np.frombuffer(b, np.uint8).reshape(high, wide, 4)
    return out[:, :, :3].copy() if out.any() else None


# ---- out of sight and back


def corner(at, size, all):
    """Where nothing of a window can be seen but one point: the lower right corner of its screen, or
    the lower left one when another screen begins on the right. The Mac doesn't let a window go
    further."""
    x, y, wide, high = at
    inside = lambda px, py: any(
        s != at and s[0] <= px < s[0] + s[2] and s[1] <= py < s[1] + s[3] for s in all
    )
    right = any(inside(x + wide + dx, y + high + dy) for dx, dy in ((5, -5), (5, 5)))
    left = any(inside(x - dx, y + high + dy) for dx, dy in ((5, -5), (5, 5)))
    return (x + 1 - size[0], y + high - 1) if right and not left else (x + wide - 1, y + high - 1)


def put(e, x, y):
    return not ax.AXUIElementSetAttributeValue(
        e, "AXPosition", ax.AXValueCreate(ax.kAXValueCGPointType, q.CGPointMake(x, y))
    )


def vanish(h):
    """The Mac can't make a window of another app see-through, so it waits in the corner of the
    screen while its card is in the hand. It stays open. Returns how to bring it
    back, or None when it can't be done: a window that fills a screen of its own stays where it
    is."""
    e, at = element(h), box(told(h))
    if e is None or attribute(e, "AXFullScreen"):
        return None
    was = spot(e)
    if not was:
        return None
    to = corner(screen(h)[0], at[2:], screens())
    back = {"window": h, "owner": int(told(h).get("kCGWindowOwnerPID") or 0), "at": list(was)}
    if not put(e, *to):
        return None
    now = spot(e)
    # it doesn't let itself be moved away
    if not now or abs(now[0] - to[0]) > at[2] / 2 or abs(now[1] - to[1]) > at[3] / 2:
        put(e, *was)
        return None
    away[h] = at
    return back


def appear(was):
    away.pop(was["window"], None)
    e = element(was["window"], was.get("owner"))
    if e is None:
        return
    # an app that is busy may not listen the first time, and a window must not be lost
    for _ in range(3):
        put(e, *was["at"])
        now = spot(e)
        if now and abs(now[0] - was["at"][0]) < 3 and abs(now[1] - was["at"][1]) < 3:
            return
        time.sleep(0.05)


def close(h):
    """The red button. An app that has something to ask, asks."""
    b = attribute(element(h), "AXCloseButton")
    return b is not None and not ax.AXUIElementPerformAction(b, "AXPress")


def activate(h):
    pid = int(told(h).get("kCGWindowOwnerPID") or 0)
    if not pid:
        return False
    ax.AXUIElementSetAttributeValue(of_app(pid), "AXFrontmost", True)
    e = element(h, pid)
    if e is not None:
        ax.AXUIElementPerformAction(e, "AXRaise")
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app:
        app.activateWithOptions_(2)
    return True


# ---- keys

HELD = 0x20000 | 0x40000 | 0x80000 | 0x100000  # Shift, Ctrl, Option, Cmd


def keys(code, flags):
    """Presses a key with others held, and lets go."""
    for down in (True, False):
        e = q.CGEventCreateKeyboardEvent(None, code, down)
        q.CGEventSetFlags(e, flags)
        q.CGEventPost(q.kCGHIDEventTap, e)


def held():
    return bool(q.CGEventSourceFlagsState(1) & HELD)


def close_tab(h, name, bare):
    """Cmd+W, the way a person would, and only if the window still shows the very page that was
    thrown."""
    if not name or not bare(title(h)).startswith(bare(name)):
        return False
    end = time.time() + 2
    while time.time() < end:
        activate(h)
        time.sleep(0.06)
        if front() == h and not held() and bare(title(h)).startswith(bare(name)):
            keys(13, 0x100000)
            return True
    return False


# ---- programs


def start(args):
    return subprocess.Popen(args, stdin=subprocess.DEVNULL)


def first(process):
    pass  # the Mac puts what you use first by itself


# ---- the clipboard, read only when the shortcut is pressed soon after something was copied

# how password managers mark what they copy
SECRET = (
    "org.nspasteboard.ConcealedType",
    "org.nspasteboard.TransientType",
    "com.agilebits.onepassword",
)


def copies():
    return int(NSPasteboard.generalPasteboard().changeCount())


def copy(text):
    p = NSPasteboard.generalPasteboard()
    p.clearContents()
    return bool(p.setString_forType_(text, "public.utf8-plain-text"))


def copied(folder, stamp):
    """What was copied last, the way pick.py wants it. Nothing of a password manager."""
    p = NSPasteboard.generalPasteboard()
    kinds = [str(t) for t in p.types() or ()]
    if any(k in SECRET for k in kinds):
        return {}
    if "public.file-url" in kinds:
        from Foundation import NSURL

        # the Finder gives a number instead of a path
        urls = [
            NSURL.URLWithString_(s).filePathURL()
            for i in p.pasteboardItems() or ()
            if (s := i.stringForType_("public.file-url"))
        ]
        return {"clip_uris": [str(u.absoluteString()) for u in urls if u]}
    if "public.utf8-plain-text" in kinds:
        return {"clip_text": str(p.stringForType_("public.utf8-plain-text") or "")}
    for kind in ("public.png", "public.tiff"):
        if kind in kinds and (d := p.dataForType_(kind)):
            import io

            from PIL import Image

            to = os.path.join(folder, f"copied-{stamp}.png")
            try:
                Image.open(io.BytesIO(bytes(d))).convert("RGB").save(to)
            except (OSError, ValueError):
                return {}
            return {"clip_image": to}
    return {}
