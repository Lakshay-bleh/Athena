"""What the window in front really shows: the address in a browser, the files chosen in the Finder,
the document in an editor, the words on the page."""

import os
import re
import threading
import time
from urllib.parse import unquote, urlsplit

from athena import pick
from athena import programs
from athena.mac import allow, ask, browser, fix, win

MOST = 100_000
TOOLS = {
    "activity monitor",
    "system settings",
    "system preferences",
    "disk utility",
    "console",
    "keychain access",
    "passwords",
}
TERMINALS = {"terminal", "iterm2", "warp", "ghostty", "kitty", "alacritty", "wezterm"}
FINDER = allow.FINDER


def known(pid):
    """(name, the name the Mac knows the app by)."""
    from AppKit import NSRunningApplication

    a = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    return (clean(a.localizedName()), str(a.bundleIdentifier() or "")) if a else ("", "")


def clean(name):
    return re.sub(r"[\u200e\u200f\u202a-\u202e]", "", str(name or "")).strip()


def about(h):
    """The first part of what throw.py is told, in the words of the Linux desktop."""
    pid, _ = win.process(h)
    name, app = known(pid)
    # a website that was installed as an app by a browser
    web = re.search(r"\.app\.([a-p]{32})", app)
    return {
        "wm_class": f"crx_{web[1]}" if web else browser.CLASS.get(app) or name.lower(),
        "title": win.title(h),
        "pid": pid,
        "app": name,
        "app_id": app,
        "window": h,
    }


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
    return patient(_inside, h, ctx, wait=2.8, other={}) if h else {}


def find(e, role, left=1500):
    """The first part of a window that is such a thing, the nearest first."""
    line = [e]
    while line and left:
        left -= 1
        one = line.pop(0)
        if win.attribute(one, "AXRole") == role:
            return one
        line += win.attribute(one, "AXChildren") or ()
    return None


def address(e):
    u = win.attribute(e, "AXURL")
    return str(u.absoluteString()) if hasattr(u, "absoluteString") else str(u or "")


def marked(whole):
    """The words that are picked on the page. Not what stands in a field of it."""
    e = win.attribute(whole, "AXFocusedUIElement")
    if e is None or win.attribute(e, "AXRole") != "AXWebArea":
        return ""
    some = win.attribute(e, "AXSelectedText")
    return str(some)[:2000] if isinstance(some, str) and some.strip() else ""


def website(top, pid, wait=1.0):
    """The address inside a program that is made of a website, such as Slack or Discord. These only
    tell it once they are asked to, see Electron's page about accessibility."""
    whole, end, url = win.of_app(pid), time.time() + wait, ""
    win.ax.AXUIElementSetAttributeValue(whole, "AXManualAccessibility", True)
    try:
        while not url and time.time() < end:
            page = find(top, "AXWebArea")
            url = address(page) if page is not None else ""
            if not url:
                time.sleep(0.1)
    finally:
        win.ax.AXUIElementSetAttributeValue(whole, "AXManualAccessibility", False)
    return url if pick.web(url) else ""


def page_of(title):
    """Where Preview's window says which page it shows: "notes.pdf – Page 3 of 10"."""
    m = re.search(r"\bpage (\d+) (?:of|/) (\d+)\)?$", title, re.I)
    return int(m[1]) if m and 0 < int(m[1]) <= int(m[2]) else None


def _inside(h, ctx):
    cls, app = (ctx.get("wm_class") or "").lower(), ctx.get("app_id") or ""
    out, top = {"name": ctx.get("title") or ""}, win.element(h, ctx.get("pid"))
    if pick.is_browser(cls):
        said = browser.front(app) if app in browser.ASKED and allow.may_ask(app) else {}
        if said.get("private"):
            out["name"] = "Private - Google Chrome (Incognito)"  # the way pick.private knows it
        # another window came to the front meanwhile
        url = (
            said.get("url")
            if said and pick.bare(said["title"])[:30] in pick.bare(ctx.get("title") or "")
            else ""
        )
        # Firefox, an installed website, or a browser that may not be asked: the page says it to
        # those who help people read
        if not url and top is not None:
            whole, end = win.of_app(ctx.get("pid") or 0), time.time() + 1.3
            if not pick.is_fox(cls):
                # the others only say it once they are asked to
                win.ax.AXUIElementSetAttributeValue(whole, "AXEnhancedUserInterface", True)
            while not url and time.time() < end:
                page = find(top, "AXWebArea")
                url = address(page) if page is not None else ""
                if not url:
                    time.sleep(0.1)
            if not pick.is_fox(cls):
                # or their windows would glide when they are moved
                win.ax.AXUIElementSetAttributeValue(whole, "AXEnhancedUserInterface", False)
        said = marked(win.of_app(ctx.get("pid") or 0))
        return {**out, "url": url or "", **({"marked": said} if said else {})}
    if cls in TERMINALS:
        out["terminal"] = True
    if cls in TOOLS:
        return {**out, "tool": True}
    if top is None:
        return out
    doc = str(win.attribute(top, "AXDocument") or "")
    if doc.startswith("file://"):
        out["url"] = doc  # Preview, TextEdit, Pages, Word: they say which file it is
    if win.attribute(win.attribute(top, "AXCloseButton"), "AXEdited"):
        out["undo"] = True
    if app == "com.apple.Preview" and (n := page_of(ctx.get("title") or "")):
        out["page"] = n
    entry = pick.phone_app(cls) or {}
    if (
        not doc
        and entry.get("web")
        and entry.get("sites")
        and (url := website(top, ctx.get("pid") or 0))
    ):
        out["url"] = url
    # its title here says neither its name nor that something isn't saved
    if app in ask.CODE and doc.startswith("file://"):
        own, path = fix.SUPPORT / ask.CODE[app], unquote(urlsplit(doc).path)
        if n := programs.line(own, path):
            out["line"] = n
        if out.get("undo") and (text := pick.notes(own).get(path)):
            out["text"] = text[:MOST]
        return out
    out.update(ask.about(app, ctx.get("title") or ""))
    if "subject" in out or "locked" in out:
        return out
    e = win.attribute(win.of_app(ctx.get("pid") or 0), "AXFocusedUIElement")
    if (
        e is not None
        and win.attribute(e, "AXSubrole") != "AXSecureTextField"
        and win.attribute(e, "AXRole") in ("AXTextArea", "AXTextField", "AXWebArea")
    ):
        some, text = win.attribute(e, "AXSelectedText"), win.attribute(e, "AXValue")
        if isinstance(some, str) and some.strip():
            out["selected"] = str(some)[:MOST]
        if isinstance(text, str) and text.strip() and win.attribute(e, "AXRole") == "AXTextArea":
            out.update({"text": str(text)[:MOST]}, **({"cut": True} if len(text) > MOST else {}))
    bar = next(
        (
            c
            for c in win.attribute(top, "AXChildren") or ()
            if win.attribute(c, "AXRole") == "AXTabGroup"
        ),
        None,
    )
    out["tabs"] = len(win.attribute(bar, "AXTabs") or ()) if bar is not None else 0
    return out


CHOSEN = """on run a
tell application "Finder"
set out to ""
repeat with f in (get selection)
set out to out & (URL of f) & linefeed
end repeat
set here to ""
try
if (count of Finder windows) > 0 then set here to URL of (target of front Finder window as alias)
end try
return out & "=" & here
end tell
end run"""


def selected(ctx):
    """The files that are chosen in the Finder window in front, or its folder."""
    if ctx.get("app_id") != FINDER or allow.may_ask(FINDER) is False:
        return None
    said = browser.script(CHOSEN)
    if said is None:
        return None
    files, folder = chosen(said)
    return pick.file_item("selected file", files) or pick.folder_item(folder)


def chosen(said):
    *files, folder = said.split("\n")
    path = lambda u: unquote(urlsplit(u).path).rstrip("/")
    return [path(u) for u in files if u.startswith("file://")], path(folder[1:])


def document(ctx, sure=False, by_name=None):
    """The file in the front window: the app has said it in inside() if it can, so here it is only
    looked for by its name, among what was opened lately and in the usual folders."""
    if sure:
        return by_name(ctx, True) if by_name else None
    parts = pick.spans(ctx.get("title") or "")
    hits = [
        p
        for p in patient(recent, wait=1, other=[])
        if os.path.basename(p) in parts and os.path.isfile(p) and not p.startswith(pick.SYSTEM)
    ]
    return pick.file_item("open file", hits[:1]) if hits else by_name(ctx) if by_name else None


def recent():
    """What was opened lately in apps that write it down for everybody."""
    from AppKit import NSDocumentController

    return [
        str(u.path())
        for u in NSDocumentController.sharedDocumentController().recentDocumentURLs() or ()
        if u.isFileURL()
    ]


# ---- what is playing. Only Spotify and Music say it; since macOS 15.4 the Mac itself keeps it to
# itself.

SPOTIFY, MUSIC = "com.spotify.client", "com.apple.Music"
PLAYING = {
    SPOTIFY: """tell application id "com.spotify.client" to return (player state as text) & linefeed & (player position as text) & linefeed & (name of current track) & linefeed & (id of current track)""",
    MUSIC: """tell application id "com.apple.Music" to return (player state as text) & linefeed & (player position as text) & linefeed & (name of current track) & linefeed & "" """,
}


def players():
    out = []
    for app, text in PLAYING.items():
        if not allow.may_ask(app):
            continue  # it doesn't run, or nobody allowed it: a throw is no moment for a question
        said = browser.script(text, wait=1)
        if said:
            out.append(player(app, said))
    return [p for p in out if p]


def player(app, said):
    state, at, title, track = (said.split("\n") + [""] * 4)[:4]
    m = re.fullmatch(r"spotify:(track|episode):(\w+)", track)
    try:
        seconds = float(at.replace(",", "."))  # some countries write 12,5
    except ValueError:
        seconds = 0
    return {
        "name": "spotify" if app == SPOTIFY else "music",
        "at": seconds,
        "url": f"https://open.spotify.com/{m[1]}/{m[2]}" if m else "",
        "title": title,
        "playing": state == "playing",
    }


def quiet():
    """Stops the music here once it plays on the phone."""
    for app in PLAYING:
        if allow.may_ask(app):
            browser.script(f'tell application id "{app}" to pause', wait=1)
