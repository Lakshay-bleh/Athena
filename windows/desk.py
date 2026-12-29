"""What the desktop does when a part of Athena asks for it: say something, play a sound, open a page, a file or an app."""
import json
import os
import re
import shutil
import socket
import winreg
from pathlib import Path

import pick
from windows import local


def ask(wait=3, **m):
    """Asks the part of Athena that is always there, beside the clock. {} when it isn't."""
    try:
        with local.Socket(local.LOCAL) as s:
            s.settimeout(wait)
            s.connect(str(pick.RUN / "card.sock"))
            s.sendall((json.dumps(m) + "\n").encode())
            return json.loads(s.makefile("r", encoding="utf-8").readline() or "{}")
    except (OSError, ValueError): return {}


def notify(*words): return ask(do="notify", title=words[0] if len(words) > 1 else "Athena", text=words[-1]).get("ok")


def play(path): return ask(do="play", path=str(path)).get("ok")


def web(url): return re.match(r"https?://", url or "")


def open(what):
    """A page, a file or a folder. An address of an app, such as spotify:, only when pick or bring made it."""
    if os.path.isdir(what):
        os.startfile(what)
        return True
    if web(what) or re.match(r"(spotify|mailto):", what) or os.path.isfile(what):
        os.startfile(what)
        return True
    return False


def launch(app):
    os.startfile("shell:AppsFolder\\" + app)
    return True


def trash(path):
    """Into the recycle bin, never gone at once."""
    import ctypes
    from ctypes import wintypes as w

    class OP(ctypes.Structure):
        _fields_ = [("hwnd", w.HWND), ("func", w.UINT), ("source", w.LPCWSTR), ("to", w.LPCWSTR), ("flags", ctypes.c_ushort), ("aborted", w.BOOL), ("names", ctypes.c_void_p), ("title", w.LPCWSTR)]
    op = OP(None, 3, os.path.abspath(path) + "\0", None, 0x40 | 0x10 | 0x4 | 0x400)
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.aborted


def program(exe):
    """Where Windows says that a program is."""
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            path = winreg.QueryValue(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}").strip('"')
            if os.path.isfile(path): return path
        except OSError: pass
    return shutil.which(exe)


def standard():
    """Your own browser, when it is one that can open a page as a window of its own."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as k: name = winreg.QueryValueEx(k, "ProgId")[0]
    except OSError: name = ""
    order = ["msedge.exe", "chrome.exe"] if "Edge" in name else ["chrome.exe", "msedge.exe"] if "Chrome" in name else ["brave.exe"] if "Brave" in name else []
    return next((p for p in map(program, order) if p), None)


def window(url, app=False):
    """Always a new window, so nothing that is open already changes. app: without tabs and address bar."""
    browser = standard()
    return [browser, f"--app={url}"] if browser and app else [browser, "--new-window", url] if browser else ["xdg-open", url]


ALL = None
def apps():
    """{name: how to start it} of everything in the Start menu, also apps from the Store."""
    global ALL
    if ALL is None:
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        try:
            items = comtypes.client.CreateObject("Shell.Application", dynamic=True).NameSpace("shell:AppsFolder").Items()
            ALL = {items.Item(i).Name: items.Item(i).Path for i in range(items.Count)}
        except (OSError, comtypes.COMError, AttributeError) as e:
            print("no apps", repr(e), flush=True)
            return {}
    return ALL


def app(name, known=None):
    """The app with this name here, for something that was thrown from the phone. The same rules as bring.laptop_app."""
    import bring
    known = known or {}
    want = bring.clean(known.get("name") or name)
    marks = [k for k in known.get("laptop", ()) if len(k) > 3 and ("web" not in known or want and (want in bring.clean(k) or bring.clean(k) in want))]
    if not want or known.get("local") or want in bring.NOT_HERE and not marks: return None
    second = None
    for n, how in apps().items():
        if not re.search(r"\.lnk$|!|\\|^[\w.-]+$", how) or web(how): continue   # a link to a website in the Start menu is no app
        c = bring.clean(n)
        if c == want: return how
        if c.startswith(want + " ") and len(want) > 3 and not re.search(r"\b(uninstall|help|readme|manual|setup)\b", c) or any(c == bring.clean(m) for m in marks): second = second or how
    return second


def downloads():
    """Many people keep their downloads on another disk."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            return Path(os.path.expandvars(winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]))
    except OSError: return Path.home() / "Downloads"


def network():
    """This computer's own name, as the phone can find it."""
    return socket.gethostname().split(".")[0]
