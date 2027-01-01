"""The few things Athena asks of Windows itself: which window is in front, how it looks, how to
hide, close and show it, and the clipboard."""

import ctypes
import os
import time
from ctypes import wintypes as w

import numpy as np

user, gdi, dwm, kernel, shell = (
    ctypes.WinDLL(n, use_last_error=True)
    for n in ("user32", "gdi32", "dwmapi", "kernel32", "shell32")
)
LRESULT, PTR = ctypes.c_ssize_t, ctypes.c_void_p


def ask(dll, name, back, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = back, args
    return f


Enum = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
each_window = ask(user, "EnumWindows", w.BOOL, Enum, w.LPARAM)
each_child = ask(user, "EnumChildWindows", w.BOOL, w.HWND, Enum, w.LPARAM)
get_front = ask(user, "GetForegroundWindow", w.HWND)
set_front = ask(user, "SetForegroundWindow", w.BOOL, w.HWND)
visible = ask(user, "IsWindowVisible", w.BOOL, w.HWND)
iconic = ask(user, "IsIconic", w.BOOL, w.HWND)
exists = ask(user, "IsWindow", w.BOOL, w.HWND)
related = ask(user, "GetWindow", w.HWND, w.HWND, w.UINT)
get_text = ask(user, "GetWindowTextW", ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int)
get_class = ask(user, "GetClassNameW", ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int)
get_long = ask(user, "GetWindowLongPtrW", LRESULT, w.HWND, ctypes.c_int)
set_long = ask(user, "SetWindowLongPtrW", LRESULT, w.HWND, ctypes.c_int, LRESULT)
set_alpha = ask(user, "SetLayeredWindowAttributes", w.BOOL, w.HWND, w.COLORREF, w.BYTE, w.DWORD)
get_alpha = ask(user, "GetLayeredWindowAttributes", w.BOOL, w.HWND, PTR, PTR, PTR)
get_rect = ask(user, "GetWindowRect", w.BOOL, w.HWND, ctypes.POINTER(w.RECT))
get_pid = ask(user, "GetWindowThreadProcessId", w.DWORD, w.HWND, ctypes.POINTER(w.DWORD))
post = ask(user, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
get_dc = ask(user, "GetDC", w.HDC, w.HWND)
free_dc = ask(user, "ReleaseDC", ctypes.c_int, w.HWND, w.HDC)
print_window = ask(user, "PrintWindow", w.BOOL, w.HWND, w.HDC, w.UINT)
affinity = ask(user, "GetWindowDisplayAffinity", w.BOOL, w.HWND, ctypes.POINTER(w.DWORD))
monitor_of = ask(user, "MonitorFromWindow", PTR, w.HWND, w.DWORD)
attribute = ask(dwm, "DwmGetWindowAttribute", ctypes.c_long, w.HWND, w.DWORD, PTR, w.DWORD)
make_dc = ask(gdi, "CreateCompatibleDC", w.HDC, w.HDC)
drop_dc = ask(gdi, "DeleteDC", w.BOOL, w.HDC)
choose = ask(gdi, "SelectObject", w.HGDIOBJ, w.HDC, w.HGDIOBJ)
drop = ask(gdi, "DeleteObject", w.BOOL, w.HGDIOBJ)
copy_bits = ask(
    gdi, "BitBlt", w.BOOL, w.HDC, *[ctypes.c_int] * 4, w.HDC, ctypes.c_int, ctypes.c_int, w.DWORD
)
open_process = ask(kernel, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
shut = ask(kernel, "CloseHandle", w.BOOL, w.HANDLE)
wait_for = ask(kernel, "WaitForSingleObject", w.DWORD, w.HANDLE, w.DWORD)
image_name = ask(
    kernel,
    "QueryFullProcessImageNameW",
    w.BOOL,
    w.HANDLE,
    w.DWORD,
    w.LPWSTR,
    ctypes.POINTER(w.DWORD),
)

STYLE, EXSTYLE = -16, -20
LAYERED, CLICK_THROUGH, TOOL, TOPMOST, NO_ACTIVATE, APP = (
    0x80000,
    0x20,
    0x80,
    8,
    0x08000000,
    0x40000,
)


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", w.DWORD),
        ("rcMonitor", w.RECT),
        ("rcWork", w.RECT),
        ("dwFlags", w.DWORD),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", w.DWORD),
        ("biWidth", w.LONG),
        ("biHeight", w.LONG),
        ("biPlanes", w.WORD),
        ("biBitCount", w.WORD),
        ("biCompression", w.DWORD),
        ("biSizeImage", w.DWORD),
        ("biXPelsPerMeter", w.LONG),
        ("biYPelsPerMeter", w.LONG),
        ("biClrUsed", w.DWORD),
        ("biClrImportant", w.DWORD),
    ]


get_monitor = ask(user, "GetMonitorInfoW", w.BOOL, PTR, ctypes.POINTER(MONITORINFO))
make_bitmap = ask(
    gdi, "CreateDIBSection", w.HBITMAP, w.HDC, PTR, w.UINT, ctypes.POINTER(PTR), w.HANDLE, w.DWORD
)


def sharp():
    """Real pixels everywhere, also on screens with another size of text."""
    try:
        user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:
        user.SetProcessDPIAware()


def title(h):
    b = ctypes.create_unicode_buffer(1024)
    get_text(h, b, 1024)
    return b.value


def kind(h):
    b = ctypes.create_unicode_buffer(256)
    get_class(h, b, 256)
    return b.value


def rect(h):
    """(x, y, width, height) of what can be seen of a window, without its invisible border."""
    r = w.RECT()
    if attribute(h, 9, ctypes.byref(r), ctypes.sizeof(r)):
        get_rect(h, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def cloaked(h):
    """Apps from the Store that sleep, and windows of another desktop, count as visible although
    they are not."""
    v = w.DWORD()
    return attribute(h, 14, ctypes.byref(v), 4) == 0 and v.value != 0


BEHIND = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Windows.UI.Core.CoreWindow",
    "XamlExplorerHostIslandWindow",
    "ForegroundStaging",
}


def ordinary(h):
    """A window of an app, not the desktop, the taskbar, a menu or Athena's own drawing."""
    if not visible(h) or iconic(h) or cloaked(h) or kind(h) in BEHIND:
        return False
    x = get_long(h, EXSTYLE)
    if x & (TOOL | NO_ACTIVATE) and not x & APP:
        return False
    return min(rect(h)[2:]) > 40 and bool(title(h))


def windows():
    """All ordinary windows, the one in front first."""
    out = []
    each_window(Enum(lambda h, _: bool(out.append(h) if ordinary(h) else None) or True), 0)
    return out


def front():
    """A dialog, such as "Save as", belongs to the window behind it."""
    h = get_front()
    for _ in range(5):
        up = h and related(h, 4)
        if not up or not ordinary(up):
            break
        h = up
    return h if h and ordinary(h) else next(iter(windows()), None)


def process(h):
    """(its number, the whole path of its program). An app from the Store lives in a frame of
    somebody else, so its own window inside is asked."""
    n = w.DWORD()
    get_pid(h, ctypes.byref(n))
    path = program(n.value)
    if os.path.basename(path).lower() == "applicationframehost.exe":
        found = []

        def look(c, _):
            m = w.DWORD()
            get_pid(c, ctypes.byref(m))
            if m.value != n.value:
                found.append(m.value)
            return not found

        each_child(h, Enum(look), 0)
        if found:
            return found[0], program(found[0])
    return n.value, path


def program(pid):
    p = open_process(0x1000, False, pid)
    if not p:
        return ""
    try:
        b, n = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
        return b.value if image_name(p, 0, b, ctypes.byref(n)) else ""
    finally:
        shut(p)


def screen(h=None):
    """The screen a window is on: (whole, without the taskbar), each as (x, y, width, height)."""
    m = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    get_monitor(monitor_of(h or get_front() or 0, 1 if not h else 2), ctypes.byref(m))
    box = lambda r: (r.left, r.top, r.right - r.left, r.bottom - r.top)
    return box(m.rcMonitor), box(m.rcWork)


class Bitmap:
    """A picture in memory that both Windows and numpy can write to. BGRA, the first row on top."""

    def __init__(self, width, height):
        head = BITMAPINFOHEADER(
            ctypes.sizeof(BITMAPINFOHEADER), width, -height, 1, 32, 0, 0, 0, 0, 0, 0
        )
        at = PTR()
        self.dc = make_dc(None)
        self.bitmap = make_bitmap(self.dc, ctypes.byref(head), 0, ctypes.byref(at), None, 0)
        if not self.bitmap:
            drop_dc(self.dc)
            raise OSError("no room for a picture")
        self.old = choose(self.dc, self.bitmap)
        self.pixels = np.ctypeslib.as_array(
            ctypes.cast(at, ctypes.POINTER(ctypes.c_ubyte)), (height, width, 4)
        )

    def close(self):
        if self.dc:
            self.pixels = None
            choose(self.dc, self.old)
            drop(self.bitmap)
            drop_dc(self.dc)
            self.dc = None


def hidden_from_pictures(h):
    """Some apps, such as password managers and banks, ask that nobody takes a picture of them."""
    v = w.DWORD()
    return bool(affinity(h, ctypes.byref(v))) and v.value != 0


def picture(h):
    """How a window looks now, also when another one is in front of it. None when it doesn't want to
    be seen."""
    if hidden_from_pictures(h) or iconic(h):
        return None
    r = w.RECT()
    get_rect(h, ctypes.byref(r))
    x, y, wide, high = rect(h)
    if min(wide, high) < 1:
        return None
    b = Bitmap(r.right - r.left, r.bottom - r.top)
    try:
        if print_window(h, b.dc, 2):
            im = b.pixels[y - r.top : y - r.top + high, x - r.left : x - r.left + wide, :3].copy()
            if im.size and im.max() > 8:
                return im
    finally:
        b.close()
    return photo(x, y, wide, high) if front() == h else None


def photo(x, y, wide, high):
    """What the screen shows there."""
    b, dc = Bitmap(wide, high), get_dc(None)
    try:
        copy_bits(b.dc, 0, 0, wide, high, dc, x, y, 0x00CC0020 | 0x40000000)
        return b.pixels[:, :, :3].copy()
    finally:
        free_dc(None, dc)
        b.close()


def vanish(h):
    """Makes a window see-through while its card is in the hand; it stays open and where it is.
    Returns how to bring it back, or None when it can't be done."""
    style = get_long(h, EXSTYLE)
    alpha, how = w.BYTE(255), w.DWORD()
    if style & LAYERED and not get_alpha(h, None, ctypes.byref(alpha), ctypes.byref(how)):
        return None  # it draws itself in its own way
    if style & LAYERED and how.value & 1:
        return None
    if not style & LAYERED:
        set_long(h, EXSTYLE, style | LAYERED)
    if not set_alpha(h, 0, 0, 2):
        if not style & LAYERED:
            set_long(h, EXSTYLE, style)
        return None
    return {
        "window": h,
        "layered": bool(style & LAYERED),
        "alpha": alpha.value if how.value & 2 else 255,
    }


def appear(was):
    h = was["window"]
    if not exists(h):
        return
    set_alpha(h, 0, was["alpha"], 2)
    if not was["layered"]:
        set_long(h, EXSTYLE, get_long(h, EXSTYLE) & ~LAYERED)
        user.RedrawWindow(w.HWND(h), None, None, 0x0485)


def close(h):
    return bool(post(h, 0x0010, 0, 0))


def activate(h):
    if set_front(h) and get_front() == h:
        return True
    # Windows guards who may come to the front; whoever shares the input may
    mine, theirs = (
        kernel.GetCurrentThreadId(),
        get_pid(get_front() or 0, None),
    )
    user.AttachThreadInput(mine, theirs, True)
    try:
        user.BringWindowToTop(w.HWND(h))
        set_front(h)
    finally:
        user.AttachThreadInput(mine, theirs, False)
    return get_front() == h


class KEY(ctypes.Structure):
    _fields_ = [
        ("wVk", w.WORD),
        ("wScan", w.WORD),
        ("dwFlags", w.DWORD),
        ("time", w.DWORD),
        ("extra", ctypes.c_size_t),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("key", KEY), ("rest", ctypes.c_ubyte * 8)]


def keys(*codes):
    """Presses keys together and lets them go again."""
    all = [
        INPUT(1, KEY(c, 0, up, 0, 0)) for order, up in ((codes, 0), (codes[::-1], 2)) for c in order
    ]
    user.SendInput(len(all), (INPUT * len(all))(*all), ctypes.sizeof(INPUT))


def held(*codes):
    return any(user.GetAsyncKeyState(c) & 0x8000 for c in codes)


def close_tab(h, name, bare):
    """Ctrl+W, the way a person would, and only if the window still shows the very page that was
    thrown."""
    if not name or not bare(title(h)).startswith(bare(name)):
        return False
    end = time.time() + 2
    while time.time() < end:
        activate(h)
        time.sleep(0.06)
        if (
            get_front() == h
            and not held(0x10, 0x11, 0x12, 0x5B, 0x5C)
            and bare(title(h)).startswith(bare(name))
        ):
            keys(0x11, 0x57)
            return True
    return False


class ENTRY(ctypes.Structure):
    _fields_ = [
        ("dwSize", w.DWORD),
        ("cntUsage", w.DWORD),
        ("pid", w.DWORD),
        ("heap", ctypes.c_size_t),
        ("module", w.DWORD),
        ("threads", w.DWORD),
        ("parent", w.DWORD),
        ("base", w.LONG),
        ("flags", w.DWORD),
        ("name", w.WCHAR * 260),
    ]


def parents(pid, most=4):
    """The programs that started this one; the browser is among them."""
    snap = ask(kernel, "CreateToolhelp32Snapshot", w.HANDLE, w.DWORD, w.DWORD)(2, 0)
    e, up = ENTRY(dwSize=ctypes.sizeof(ENTRY)), {}
    first, following = (
        ask(kernel, n, w.BOOL, w.HANDLE, ctypes.POINTER(ENTRY))
        for n in ("Process32FirstW", "Process32NextW")
    )
    more = first(snap, ctypes.byref(e))
    while more:
        up[e.pid] = e.parent
        more = following(snap, ctypes.byref(e))
    shut(snap)
    out = []
    while pid in up and up[pid] and len(out) < most and up[pid] not in out:
        pid = up[pid]
        out.append(pid)
    return out


def first(process):
    """Goes before other programs from now on."""
    kernel.SetPriorityClass(w.HANDLE(int(process._handle)), 0x8000)


def start(args):
    """The program that will throw next. Until then it goes behind the others."""
    import subprocess

    return subprocess.Popen(args, creationflags=0x08000000 | 0x4000, stdin=subprocess.DEVNULL)


# ---- the clipboard, read only when the shortcut is pressed

# the kind of our own notebook window; Windows asks nobody when the clipboard is read
OURS, CHEAP_TO_READ = (
    "TkTopLevel",
    True,
)

clip_open = ask(user, "OpenClipboard", w.BOOL, w.HWND)
clip_has = ask(user, "IsClipboardFormatAvailable", w.BOOL, w.UINT)
clip_get = ask(user, "GetClipboardData", w.HANDLE, w.UINT)
clip_name = ask(user, "RegisterClipboardFormatW", w.UINT, w.LPCWSTR)
lock_memory = ask(kernel, "GlobalLock", PTR, w.HGLOBAL)
free_memory = ask(kernel, "GlobalUnlock", w.BOOL, w.HGLOBAL)
size_memory = ask(kernel, "GlobalSize", ctypes.c_size_t, w.HGLOBAL)
file_name = ask(shell, "DragQueryFileW", w.UINT, w.HANDLE, w.UINT, w.LPWSTR, w.UINT)
# how password managers mark what they copy
SECRET = (
    "ExcludeClipboardContentFromMonitorProcessing",
    "Clipboard Viewer Ignore",
)


def memory(h):
    at = lock_memory(h)
    if not at:
        return b""
    try:
        return ctypes.string_at(at, size_memory(h))
    finally:
        free_memory(h)


def copied(folder, stamp):
    """What was copied last, the way pick.py wants it. Nothing of a password manager."""
    if any(clip_has(clip_name(s)) for s in SECRET):
        return {}
    for _ in range(10):
        if clip_open(None):
            break
        time.sleep(0.02)
    else:
        return {}
    try:
        if clip_has(15):
            h = clip_get(15)
            out = []
            for i in range(file_name(h, 0xFFFFFFFF, None, 0) if h else 0):
                b = ctypes.create_unicode_buffer(32768)
                file_name(h, i, b, 32768)
                out.append(b.value)
            from pathlib import Path

            return {"clip_uris": [Path(f).as_uri() for f in out]}
        if clip_has(13):
            return {"clip_text": memory(clip_get(13)).decode("utf-16-le", "ignore").split("\0")[0]}
        if clip_has(8) and (dib := memory(clip_get(8))):
            to = f"{folder}\\copied-{stamp}.png"
            return {"clip_image": to} if bitmap(dib, to) else {}
    finally:
        user.CloseClipboard()
    return {}


def bitmap(dib, to):
    """A copied picture has no file header."""
    import io
    import struct

    from PIL import Image

    head, bits, how, used = (
        struct.unpack_from("<I", dib)[0],
        *struct.unpack_from("<HI", dib, 14),
        struct.unpack_from("<I", dib, 32)[0],
    )
    start = (
        14
        + head
        + (12 if how == 3 and head == 40 else 0)
        + 4 * (used or (1 << bits if bits <= 8 else 0))
    )
    try:
        Image.open(
            io.BytesIO(b"BM" + struct.pack("<IHHI", 14 + len(dib), 0, 0, start) + dib)
        ).convert("RGB").save(to)
    except (OSError, ValueError):
        return False
    return True


def copies():
    return user.GetClipboardSequenceNumber()


def copy(text):
    """Puts text on the clipboard."""
    take, put = (
        ask(kernel, "GlobalAlloc", w.HGLOBAL, w.UINT, ctypes.c_size_t),
        ask(user, "SetClipboardData", w.HANDLE, w.UINT, w.HANDLE),
    )
    b = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le") + b"\0\0"
    h = take(2, len(b))
    at = h and lock_memory(h)
    if not at:
        return False
    ctypes.memmove(at, b, len(b))
    free_memory(h)
    for _ in range(10):
        if clip_open(None):
            break
        time.sleep(0.02)
    else:
        return False
    try:
        user.EmptyClipboard()
        return bool(put(13, h))  # it belongs to Windows now
    finally:
        user.CloseClipboard()
