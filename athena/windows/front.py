"""What the window in front really shows: the address in a browser, the files chosen in the
Explorer, the document in an editor, the words on the page."""

import ctypes
import os
import re
import shlex
import threading
from pathlib import Path
from urllib.parse import unquote, urlsplit

from athena import pick
from athena.windows import ask, win

EDIT, DOCUMENT, TAB = 50004, 50030, 50019
NAME, CONTROL, VALUE = 30005, 30003, 30045
MOST = 100_000
TOOLS = {"taskmgr", "regedit", "mmc", "devmgmt", "systemsettings", "control", "perfmon", "cmd"}
TERMINALS = {
    "windowsterminal",
    "conhost",
    "powershell",
    "pwsh",
    "cmd",
    "wezterm-gui",
    "alacritty",
    "mintty",
}


def com():
    import comtypes

    comtypes.CoInitialize()
    return comtypes


def number(h):
    """The name Windows knows an app's window by. An installed web app has one of its own."""
    comtypes = com()
    from comtypes import GUID

    class KEY(ctypes.Structure):
        _fields_ = [("id", GUID), ("n", ctypes.c_uint32)]

    class VARIANT(ctypes.Structure):
        _fields_ = [
            ("kind", ctypes.c_ushort),
            ("a", ctypes.c_ushort * 3),
            ("text", ctypes.c_wchar_p),
            ("b", ctypes.c_void_p),
        ]

    store = ctypes.c_void_p()
    if ctypes.windll.shell32.SHGetPropertyStoreForWindow(
        ctypes.c_void_p(h),
        ctypes.byref(GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")),
        ctypes.byref(store),
    ):
        return ""
    table = ctypes.cast(
        ctypes.cast(store, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p)
    )
    get = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(
        table[5]
    )
    free = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])
    v = VARIANT()
    try:
        return (
            (v.text or "")
            if get(
                store,
                ctypes.byref(KEY(GUID("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"), 5)),
                ctypes.byref(v),
            )
            == 0
            and v.kind == 31
            else ""
        )
    finally:
        ctypes.windll.ole32.PropVariantClear(ctypes.byref(v))
        free(store)


def about(h):
    """The first part of what throw.py is told, in the words of the Linux desktop."""
    pid, path = win.process(h)
    exe = Path(path).stem.lower()
    try:
        web = re.search(r"_crx_([a-p]{32})", number(h))
    except Exception:
        web = None
    if exe == "explorer" and win.kind(h) not in ("CabinetWClass", "ExploreWClass"):
        exe = ""
    return {
        "wm_class": f"crx_{web[1]}" if web else exe,
        "title": win.title(h),
        "pid": pid,
        "app": describe(path) or exe.capitalize(),
        "app_id": exe,
        "window": h,
    }


def describe(path):
    """The name an app gives itself, such as "Google Chrome"."""
    v = ctypes.windll.version
    n = v.GetFileVersionInfoSizeW(path, None)
    if not n:
        return ""
    b = ctypes.create_string_buffer(n)
    at, long = ctypes.c_void_p(), ctypes.c_uint()
    if (
        not v.GetFileVersionInfoW(path, 0, n, b)
        or not v.VerQueryValueW(
            b, "\\VarFileInfo\\Translation", ctypes.byref(at), ctypes.byref(long)
        )
        or not long.value
    ):
        return ""
    a, c = (ctypes.c_ushort * 2).from_address(at.value)
    if not v.VerQueryValueW(
        b,
        f"\\StringFileInfo\\{a:04x}{c:04x}\\FileDescription",
        ctypes.byref(at),
        ctypes.byref(long),
    ):
        return ""
    return ctypes.wstring_at(at.value, long.value).rstrip("\0").strip()[:60]


def patient(f, *a, wait=3.0, other=None):
    """Some apps never answer. Then the throw goes on without them."""
    got = []

    def go():
        try:
            got.append(f(*a))
        except Exception as e:
            print("not asked", f.__name__, repr(e), flush=True)

    t = threading.Thread(target=go, daemon=True)
    t.start()
    t.join(wait)
    return got[0] if got else other


def inside(ctx, how=""):
    """The same questions as front.py answers on Linux."""
    h = ctx.get("window")
    return patient(_inside, h, (ctx.get("wm_class") or "").lower(), wait=2.5, other={}) if h else {}


def asked(cls, title):
    com()
    return ask.about(cls, title)


def marked(page, U):
    """The words that are picked on the page."""
    try:
        p = page and page.GetCurrentPattern(10014)
        some = p.QueryInterface(U.IUIAutomationTextPattern).GetSelection() if p else None
        return some.GetElement(0).GetText(2000).strip() if some and some.Length else ""
    except Exception:
        return ""  # this browser doesn't tell it


def _inside(h, cls):
    com()
    import comtypes.client

    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen import UIAutomationClient as U

    uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
    top = uia.ElementFromHandle(h)
    out = {"name": top.CurrentName or ""}

    def find(kind, scope=4):
        e = top.FindFirst(scope, uia.CreatePropertyCondition(CONTROL, kind))
        return e if e else None

    def value(e):
        v = e and e.GetCurrentPropertyValue(VALUE)
        return v if isinstance(v, str) else ""

    if pick.is_browser(cls):
        page = value(find(DOCUMENT))  # the page itself knows its whole address
        if not (pick.web(page) or page.startswith("file://")):
            bar = value(find(EDIT)).strip()
            page = (
                bar
                if pick.web(bar) or bar.startswith("file:///")
                else "https://" + bar
                if re.match(r"[\w-]+(\.[\w-]+)+(:\d+)?(/\S*)?$", bar)
                else ""
            )
        said = marked(find(DOCUMENT), U)
        return {**out, "url": page, **({"marked": said} if said else {})}
    if cls in TERMINALS:
        out["terminal"] = True
    if cls in TOOLS:
        return {**out, "tool": True}
    out.update(patient(asked, cls, out["name"], wait=1.2, other={}))
    entry = pick.phone_app(cls) or {}
    if entry.get("web") and entry.get("sites") and pick.web(page := value(find(DOCUMENT))):
        out["url"] = page  # Slack, Discord and Teams are made of a website
    for e in (uia.GetFocusedElement(), find(DOCUMENT), find(EDIT)):
        try:
            if not e or e.CurrentIsPassword or e.CurrentProcessId != top.CurrentProcessId:
                continue
            p = e.GetCurrentPattern(10014)
            if not p:
                continue
            t = p.QueryInterface(U.IUIAutomationTextPattern)
            chosen = t.GetSelection()
            some = (
                "".join(chosen.GetElement(i).GetText(MOST) for i in range(chosen.Length))
                if chosen and chosen.Length
                else ""
            )
            text = t.DocumentRange.GetText(MOST + 1).replace("\r\n", "\n").replace("\r", "\n")
            if len(text) > MOST:
                out["cut"], text = True, text[:MOST]
            if some.strip():
                out["selected"] = some
            if text.strip():
                out["text"] = text
            break
        except comtypes.COMError:
            continue
    tabs = top.FindAll(4, uia.CreatePropertyCondition(CONTROL, TAB))
    out["tabs"] = tabs.Length if tabs else 0
    return out


def selected(ctx):
    """The files that are chosen in the Explorer window in front, or its folder."""
    if win.kind(ctx.get("window") or 0) not in ("CabinetWClass", "ExploreWClass"):
        return None
    got = patient(_selected, ctx["window"], ctx.get("title") or "", wait=2.5)
    if not got:
        return None
    files, folder = got
    return pick.file_item("selected file", files) or pick.folder_item(folder)


def _selected(h, title):
    com()
    import comtypes.client

    all, found = comtypes.client.CreateObject("Shell.Application", dynamic=True).Windows(), []
    for i in range(all.Count):
        one = all.Item(i)
        if not one or one.HWND != h:
            continue
        try:
            view = one.Document
            folder = view.Folder.Self.Path
            items = view.SelectedItems()
            found.append(([items.Item(n).Path for n in range(items.Count)], folder))
        except Exception:
            continue
    if len(found) > 1:  # Windows 11 has tabs in the Explorer; the title says which one is in front
        found = [
            f for f in found if title.startswith(os.path.basename(f[1].rstrip("\\")) or f[1])
        ] or found[:1]
    return found[0] if found else None


def command_line(pid):
    """What a program was started with."""
    p = win.open_process(0x1000, False, pid)
    if not p:
        return []
    try:
        n, b = ctypes.c_ulong(), ctypes.create_string_buffer(66000)
        if ctypes.windll.ntdll.NtQueryInformationProcess(
            ctypes.c_void_p(p), 60, b, len(b), ctypes.byref(n)
        ):
            return []
        long, at = ctypes.c_ushort.from_buffer(b).value, ctypes.c_void_p.from_buffer(b, 8).value
        line = ctypes.wstring_at(at, long // 2) if at else ""
    finally:
        win.shut(p)
    try:
        return [a.strip('"') for a in shlex.split(line, posix=False)][1:]
    except ValueError:
        return []


OFFICE = {
    "winword": ("Word.Application", "ActiveDocument"),
    "excel": ("Excel.Application", "ActiveWorkbook"),
    "powerpnt": ("PowerPoint.Application", "ActivePresentation"),
    "photoshop": ("Photoshop.Application", "ActiveDocument"),
}


def office(cls):
    """Word, Excel, PowerPoint and Photoshop say themselves which file is open."""
    com()
    import comtypes.client

    name, what = OFFICE[cls]
    d = getattr(comtypes.client.GetActiveObject(name, dynamic=True), what)
    return d.FullName, bool(d.Saved)


def recent(names):
    """Files with one of these names that were opened lately. Windows keeps a shortcut to each."""
    com()
    import comtypes.client

    shell, out = comtypes.client.CreateObject("WScript.Shell", dynamic=True), []
    box = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Recent"
    for f in sorted(box.glob("*.lnk"), key=lambda f: -f.stat().st_mtime)[:400]:
        if f.stem in names or Path(f.stem).stem in names:
            out.append(shell.CreateShortcut(str(f)).TargetPath)
    return [p for p in out if p and os.path.isfile(p)]


def system(path):
    low = os.path.normcase(os.path.abspath(path))
    return any(
        low.startswith(os.path.normcase(os.environ[k]) + os.sep)
        for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")
        if os.environ.get(k)
    )


def document(ctx, sure=False, by_name=None):
    """The file in the front window: from Office itself, from what the program was started with,
    from the files opened lately, else by its name in the usual folders."""
    cls, title = (ctx.get("wm_class") or "").lower(), ctx.get("title") or ""
    if cls in OFFICE and (got := patient(office, cls, wait=2)):
        path, saved = got
        if os.path.isfile(path) and ask.same(path, title):
            return dict(
                pick.file_item("open file", [path]),
                **({} if saved else {"old": True, "stay": True}),
            )
    if sure:
        return None
    parts = pick.spans(title)
    fits = lambda p: os.path.basename(p) in parts or len(Path(p).stem) > 1 and Path(p).stem in parts
    given = [
        os.path.abspath(a)
        for a in command_line(ctx.get("pid") or 0)
        if len(a) > 3 and not a.startswith(("-", "/")) and os.path.isfile(a)
    ]
    for paths in (lambda: given, lambda: patient(recent, parts, wait=1.5, other=[])):
        hits = list(dict.fromkeys(p for p in paths() if fits(p) and not system(p)))
        if hits:
            return pick.file_item(
                "open file", [next((p for p in hits if os.path.basename(p) in parts), hits[0])]
            )
    return by_name(ctx) if by_name else None


def real(path):
    """ "/C:/notes.txt" from the address file:///C:/notes.txt is a path here."""
    path = str(path)
    return os.path.normpath(path.lstrip("/")) if re.match(r"/+[A-Za-z]:[/\\]", path) else path


# ---- what is playing


def players():
    return patient(_players, wait=1.5, other=[])


async def _sessions():
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as M

    return list((await M.request_async()).get_sessions())


def _players():
    import asyncio
    import datetime

    async def all():
        out = []
        for s in await _sessions():
            info, line, about = (
                s.get_playback_info(),
                s.get_timeline_properties(),
                await s.try_get_media_properties_async(),
            )
            going = int(info.playback_status) == 4
            at = line.position.total_seconds()
            if going and at:
                # browsers say it only now and then
                at += max(
                    0,
                    min(
                        600,
                        (
                            datetime.datetime.now(datetime.timezone.utc) - line.last_updated_time
                        ).total_seconds(),
                    ),
                )
            out.append(
                {
                    "name": Path(s.source_app_user_model_id.split("!")[0])
                    .stem.split(".")[-1]
                    .split("_")[0]
                    .lower(),
                    "at": at,
                    "url": "",
                    "title": about.title,
                    "playing": going,
                }
            )
        return out

    return asyncio.run(all())


def quiet():
    """Stops the music here once it plays on the phone."""
    import asyncio

    async def all():
        for s in await _sessions():
            if int(s.get_playback_info().playback_status) == 4:
                await s.try_pause_async()

    patient(lambda: asyncio.run(all()), wait=2)


def path_of(address):
    return real(unquote(urlsplit(address).path))
