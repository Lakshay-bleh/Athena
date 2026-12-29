"""Decides what to throw. Best guess first; pressing the shortcut again moves to the next one."""
import json, os, re, socket, sqlite3, subprocess, time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urlsplit

RUN = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "grab-throw"
MOST = 30  # files in one throw
FRESH = 20  # seconds a copy counts as "just copied"
MEDIA = ("youtube.com", "youtu.be", "open.spotify.com", "soundcloud.com", "jiosaavn.com", "gaana.com", "music.apple.com",
         "music.amazon.in", "music.amazon.com", "netflix.com", "primevideo.com", "hotstar.com", "vimeo.com", "twitch.tv")

def web(url):
    try: p = urlsplit((url or "").strip())
    except ValueError: return None
    return url.strip() if p.scheme in ("http", "https") and p.netloc and not re.search(r"\s", url.strip()) else None

def is_media(url):
    h = (urlsplit(url).hostname or "").lower()
    return any(h == m or h.endswith("." + m) for m in MEDIA)

def short(s, n=34):
    s = (s or "").encode("ascii", "ignore").decode().strip()
    return s if len(s) <= n else s[:n - 3] + "..."

def bare(title):
    """Chrome's title without the count in front, which changes at any moment: "(434) YouTube"."""
    return re.sub(r"^\(\d+\+?\)\s*", "", title or "")

def link(url, title, kind=None, tab=None):
    return {"tab": tab, "kind": kind or ("song" if is_media(url) else "page"), "send": "link", "value": url,
            "label": short(title) or short(urlsplit(url).hostname)}

def shows(title, tab):
    """Whether a window's title belongs to this tab. An installed web app puts its own name in front: "Mail - Inbox (3)"."""
    a, b = bare(title), bare(tab.get("title")); return bool(b) and (a.startswith(b) or page_name(title).endswith(" - " + tab["title"]) or a.endswith(" - " + b))

def page_name(title):
    """The page title inside a browser's window title."""
    return bare(re.sub(r" [-\u2013\u2014] (Google Chrome|Chromium|Mozilla Firefox|Brave|Vivaldi|Opera|Microsoft\u200b? Edge)( [-\u2013\u2014] .*)?$", "", title or ""))

BROWSERS = ("chrome", "chromium", "crx_", "firefox", "brave", "edge", "vivaldi", "opera")
def is_browser(cls): return any(b in cls for b in BROWSERS)

def from_firefox(ctx):
    """Firefox has no add-on of ours, but it says its own address. A private window is left alone."""
    title = ctx.get("title") or ""
    if "Private Browsing" in title: return None
    url = inside(ctx).get("url") or ""
    return {"url": url, "title": page_name(title), "active": True, "focused": True} if page_name(title) and (web(url) or url.startswith("file://")) else None

def from_history(title, home=Path.home()):
    """The address of the page in front when the add-on is silent: the newest visit with exactly this title. Read on this laptop only.
    A private window is not in the history, so it is never found."""
    name, best = page_name(title), None
    if not name: return None
    like = "%" + re.sub(r"([%_\\])", r"\\\1", name)
    stores = [(h, "urls", "last_visit_time/1000000-11644473600") for d in (".config/google-chrome", ".config/chromium", "snap/chromium/common/chromium", ".config/BraveSoftware/Brave-Browser", ".config/microsoft-edge") for h in (home / d).glob("*/History")]
    stores += [(h, "moz_places", "last_visit_date/1000000") for d in (".mozilla/firefox", "snap/firefox/common/.mozilla/firefox") for h in (home / d).glob("*/places.sqlite")]
    for h, table, when in stores:
        try:
            db = sqlite3.connect(f"file:{h}?mode=ro&immutable=1", uri=True)
            for url, t, at in db.execute(f"select url, title, {when} from {table} where title like ? escape '\\' order by 3 desc limit 20", (like,)):
                if bare(t) == name and (web(url) or url.startswith("file://")) and (not best or at > best[1]): best = (url, at); break
            db.close()
        except sqlite3.Error: pass
    return {"url": best[0], "title": name, "active": True, "focused": True} if best else None

def page(tab, players=()):
    """A tab is a link, or the file itself when Chrome shows one from this laptop."""
    if tab["url"].startswith("file://"): i = file_item("open file", [unquote(urlsplit(tab["url"]).path)]); return i and dict(i, tab=tab)
    url = lan(tab["url"])
    return url and dict(link(at_moment(url, tab.get("title") or "", players), tab.get("title"), tab=tab), title=bare(tab.get("title")), address=tab["url"])

# One list for the laptop and the phone, in the phone app's folder: docs/apps.md says how to add one.
KNOWN = json.loads((Path(__file__).resolve().parent / "phone-app/app/src/main/assets/apps.json").read_text())

def inside(ctx):
    """What the app in front says it shows, whatever app it is."""
    try: return json.loads(subprocess.run(["/usr/bin/python3", str(Path(__file__).with_name("front.py")), str(int(ctx.get("pid") or 0)), ctx.get("title") or "", ctx.get("wm_class") or ""], capture_output=True, text=True, timeout=3).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired): return {}

def text_file(text, name):
    """Text goes as a file, so it opens on the S26 instead of only being copied."""
    f = RUN / (re.sub(r"[^\w .-]", "", name or "Text").strip()[:40] + ".txt"); f.parent.mkdir(mode=0o700, exist_ok=True)
    f.touch(0o600); f.write_text(text); return str(f)

def lan(url, ip=None):
    """A page served by this laptop (localhost) opens on the S26 through the laptop's own address, if it listens there."""
    p = urlsplit(url)
    if p.hostname not in ("localhost", "127.0.0.1", "0.0.0.0"): return url
    try:
        if not ip:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: s.connect(("8.8.8.8", 9)); ip = s.getsockname()[0]
        port = p.port or (443 if p.scheme == "https" else 80); socket.create_connection((ip, port), .4).close()
        return p._replace(netloc=f"{ip}:{port}").geturl()
    except OSError: return None

def at_moment(url, title, players):
    """A YouTube video goes on where it was."""
    if not re.match(r"https://(www\.|m\.)?youtube\.com/watch\?", url): return url
    for p in players:
        if p.get("at", 0) > 5 and p.get("title") and bare(title).startswith(p["title"]): return re.sub(r"&t=[^&#]*", "", url).split("#")[0] + f"&t={int(p['at'])}s"
    return url

def moment(path, players, cls=""):
    """Seconds into a video or song that is a file here."""
    name = os.path.basename(path)
    return next((p["at"] for p in players if p.get("at") and (not p.get("url") and not p.get("title") and p.get("name", "-") in cls or os.path.basename(unquote(urlsplit(p.get("url") or "").path)) == name or p.get("title") in (name, Path(name).stem))), 0)

def code_file(ctx, store=Path.home() / ".config/Code/User/globalStorage/state.vscdb"):
    """The file open in VS Code, found by the file and folder names in its title."""
    m = re.match(r"^\u25cf?\s*(.+?) - (.+?) - Visual Studio Code", ctx.get("title") or "")
    alone = None if m else re.match(r"^\u25cf?\s*(.+?) - Visual Studio Code", ctx.get("title") or "")
    if not m and not alone: return None
    try:
        db = sqlite3.connect(f"file:{store}?mode=ro", uri=True); r = db.execute("select value from ItemTable where key='history.recentlyOpenedPathsList'").fetchone(); db.close()
        old = json.loads(r[0])["entries"] if r else []
    except (sqlite3.Error, ValueError, KeyError): return None
    if alone:   # one file, without a folder
        f = next((f for e in old if os.path.basename(f := unquote(urlsplit(e.get("fileUri") or "").path)) == alone[1]), None); i = f and file_item("open file", [f]); return i and dict(i, stay=True)
    near = [unquote(urlsplit(e.get("folderUri") or "").path) for e in old]
    for d in near:
        if not d or os.path.basename(d.rstrip("/")) != m[2].split(" ")[0]: continue
        for n, (at, dirs, files) in enumerate(os.walk(d)):
            dirs[:] = [x for x in dirs if not x.startswith(".") and x not in ("node_modules", "build", "venv")]
            if m[1] in files: return dict(file_item("open file", [os.path.join(at, m[1])]), stay=True)   # the editor itself stays open
            if n > 3000: break
    return None

def file_item(kind, files):
    """Files go as they are; folders are zipped when sent."""
    files = [f for f in files if os.path.isfile(f) or os.path.isdir(f)]
    if not files: return None
    if len(files) > MOST: return {"kind": kind, "send": "none", "value": files, "label": "", "why": f"{len(files)} files is too many at once (most: {MOST}). Put them in a folder and throw the folder."}
    return {"kind": kind, "send": "files", "value": files, "label": short(os.path.basename(files[0])) + (f" +{len(files)-1}" if len(files) > 1 else "")}

def selected_item(ctx):
    """What is selected in the Files window in front."""
    if "nautilus" not in (ctx.get("wm_class") or "").lower(): return None
    try: r = json.loads(subprocess.run(["/usr/bin/python3", str(Path(__file__).with_name("selected.py")), ctx.get("title") or ""], capture_output=True, text=True, timeout=4).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired): return None
    item = file_item("selected file", r["paths"])
    if r["missing"]:  # never send only part of a selection
        return {"kind": "selected file", "send": "none", "value": ["missing"], "label": "", "why": "Couldn't read every selected file. Press Ctrl+C on them, then Win+G."}
    return item

def clip_item(ctx):
    uris = ctx.get("clip_uris") or []
    t = (ctx.get("clip_text") or "").strip().splitlines()
    if t and t[0] in ("x-special/nautilus-clipboard", "x-special/gnome-copied-files", "copy", "cut"): uris = uris or t  # files copied on the desktop
    files = file_item("copied file", [unquote(urlsplit(u).path) for u in uris if u.startswith("file://")])
    if files: return files
    if ctx.get("clip_image") and os.path.isfile(ctx["clip_image"]): return {"kind": "copied picture", "send": "files", "value": [ctx["clip_image"]], "label": ""}
    t = ctx.get("clip_text")
    if not t or not t.strip(): return None
    if web(t): return dict(link(t.strip(), ""), kind="copied link")
    return {"kind": "copied text", "send": "text", "value": t[:100000], "label": f"{len(t)} characters"}

SYSTEM = tuple(f"/{d}/" for d in "bin boot dev etc lib lib32 lib64 opt proc root sbin snap sys usr var".split())   # never something of the system; a USB stick or a network folder is fine
def open_document(ctx):
    """The file shown in the front window (PDF, photo, video, document), matched by its name in the title."""
    title, found = ctx.get("title") or "", {}
    def look(path, when=0):
        name = os.path.basename(path); stem = os.path.splitext(name)[0]
        if len(stem) > 3 and (name in title or (len(stem) > 7 and stem in title)) and not path.startswith(SYSTEM) and "/." not in path and os.path.isfile(path):
            found[path] = (name in title, len(name), when)
    try:
        for fd in os.scandir(f"/proc/{int(ctx.get('pid') or 0)}/fd"):
            try: look(os.readlink(fd.path), "9")
            except OSError: pass
    except (OSError, ValueError): pass
    try:
        cwd = os.readlink(f"/proc/{int(ctx.get('pid') or 0)}/cwd")
        for arg in Path(f"/proc/{int(ctx.get('pid') or 0)}/cmdline").read_bytes().split(b"\0")[1:]:
            a = arg.decode(errors="ignore"); look(os.path.normpath(os.path.join(cwd, unquote(urlsplit(a).path) if a.startswith("file://") else a)), "8")
    except (OSError, ValueError): pass
    try:
        for b in ET.parse(Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "recently-used.xbel").getroot().iter("bookmark"):
            u = b.get("href", "")
            if u.startswith("file://"): look(unquote(urlsplit(u).path), b.get("modified") or "")
    except (OSError, ET.ParseError): pass
    if not found and re.search(r"\.\w{2,5}\b", title):   # nobody remembers it, so search the usual folders for a second
        end = time.monotonic() + 1
        for top in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music", "code", ""):
            for at, dirs, files in os.walk(Path.home() / top):
                dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "build", "venv", "snap")]
                for f in files:
                    if len(f) > 5 and "." in f and f in title: look(os.path.join(at, f), str(os.path.getmtime(os.path.join(at, f))) if os.path.exists(os.path.join(at, f)) else "")
                if time.monotonic() > end: break
            if found or time.monotonic() > end: break
    if not found: return None
    best = max(found, key=lambda p: (found[p][0], found[p][1], str(found[p][2])))
    return {"kind": "open file", "send": "files", "value": [best], "label": short(os.path.basename(best))}

def choices(ctx, tabs, players, thrown_copy=None):
    """ctx: from the desktop add-on. tabs: active/audible Chrome tabs. players: Spotify and similar."""
    out, seen = [], set()
    def add(i):
        key = i and json.dumps(i["value"])
        if i and key not in seen: seen.add(key); out.append(i)
    clip = clip_item(ctx)
    fresh = clip and ctx.get("clip_age") is not None and ctx["clip_age"] <= FRESH and not (thrown_copy and ctx.get("copy_id") == thrown_copy)
    add(selected_item(ctx))  # files picked in the front window beat a copy
    if fresh: add(clip)
    cls, title = (ctx.get("wm_class") or "").lower(), ctx.get("title") or ""
    if is_browser(cls):
        ok = lambda u: web(u) or (u or "").startswith("file://")
        fox = "firefox" in cls   # the tabs are Chrome's, so they say nothing about Firefox
        act = [] if fox else [t for t in tabs if t.get("active") and ok(t.get("url"))]
        hit = [t for t in sorted(act, key=lambda t: not t.get("focused")) if shows(title, t)] or [t for t in [fox and from_firefox(ctx) or from_history(title)] if t] or [t for t in act if t.get("focused")]
        if hit: add(page(hit[0], players))
    elif cls:
        said = inside(ctx); url = said.get("url") or ""
        if url.startswith("file://"): add(file_item("open file", [unquote(urlsplit(url).path)]))
        elif web(url) and lan(url): add(dict(link(lan(url), title), kind="page in app"))
        if "code" in cls: add(code_file(ctx))
        doc = open_document(ctx)
        if doc: doc = dict(doc, at=moment(doc["value"][0], players, cls), page=said.get("page"))
        add(doc)
        for p in players:
            if (p.get("url") or "").startswith("file://") and p.get("name", "-") in cls: add(file_item("open file", [unquote(urlsplit(p["url"]).path)]))
        if "spotify" in cls:
            for p in players:
                if web(p.get("url")): add(link(p["url"], p.get("title"), "song"))
        text = (said.get("text") or "").strip()
        if len(text) > 1: add({"kind": "text", "send": "files", "value": [text_file(text, said.get("app") or title)], "label": short(said.get("app") or title)})
        name = next((n for n in (ctx.get("app"), said.get("app"), title.split(" - ")[-1]) if n and not re.search(r"[_.]\w*\d|\w\.\w+\.", n)), (ctx.get("wm_class") or "").split(".")[-1])
        known = next((a for a in KNOWN if any(k in cls for k in a.get("laptop", ()))), {})
        add({"kind": "app", "send": "app", "value": " ".join(known.get("android", ())), "store": known.get("store", True), "name": known.get("name") or name, "label": short(name), "shot": ctx.get("shot")})
    else:   # the desktop could not say what is in front
        for t in tabs:
            if t.get("active") and t.get("focused") and web(t.get("url")): add(link(t["url"], t.get("title"), tab=t))
    songs = [p for p in players if web(p.get("url"))]
    for t in tabs:
        if t.get("audible") and web(t.get("url")) and is_media(t["url"]): add(link(t["url"], t.get("title"), "song", t))
    for p in songs:
        if p.get("playing"): add(link(p["url"], p.get("title"), "song"))
    if ctx.get("shot") and os.path.isfile(ctx["shot"]): add({"kind": "screenshot", "send": "files", "value": [ctx["shot"]], "label": ""})
    if not fresh: add(clip)
    return out

def chrome_do(sock, **order):
    """Lift, put back or close one tab, in the Chrome that owns it."""
    try:
        with socket.socket(socket.AF_UNIX) as c:
            c.settimeout(2.5); c.connect(sock); c.sendall(json.dumps(order).encode()); return bool(json.loads(c.recv(65536) or b"{}").get("ok"))
    except (OSError, ValueError, AttributeError): return False

def close_tab(tab, url):
    """Closes the tab that was thrown. Some pages change their own address all the time, such as a map; the add-on only closes the address it is told, so then it is asked again."""
    if chrome_do(tab["sock"], do="close", id=tab["id"], url=url): return True
    chrome_do(tab["sock"], do="back", id=tab["id"]); now = next((t["url"] for t in chrome_tabs() if t.get("id") == tab["id"] and t["sock"] == tab["sock"]), None)
    if not now or now == url or urlsplit(now)[:2] != urlsplit(url)[:2]: return False   # it is gone, or it asks about unsaved work, or it is another site by now
    return chrome_do(tab["sock"], do="close", id=tab["id"], url=now)

def chrome_tabs():
    tabs = []
    for s in RUN.glob("chrome-*.sock"):
        try:
            with socket.socket(socket.AF_UNIX) as c:
                c.settimeout(1.5); c.connect(str(s)); c.sendall(b'"tabs"'); data = b""
                while part := c.recv(65536): data += part
            tabs += [dict(t, sock=str(s)) for t in json.loads(data or b"[]")]
        except ConnectionRefusedError: s.unlink(missing_ok=True)
        except (OSError, ValueError): pass
    return tabs

def _bus(dest, method, *args):
    return subprocess.run(["gdbus", "call", "--session", "--timeout", "2", "--dest", dest, "--object-path", "/org/mpris/MediaPlayer2" if "mpris" in dest else "/",
                           "--method", method, *args], capture_output=True, text=True).stdout

def players():
    out = []
    for d in set(re.findall(r"org\.mpris\.MediaPlayer2\.[\w.-]+", _bus("org.freedesktop.DBus", "org.freedesktop.DBus.ListNames"))):
        get = lambda k: _bus(d, "org.freedesktop.DBus.Properties.Get", "org.mpris.MediaPlayer2.Player", k)
        meta = get("Metadata"); f = lambda k: (re.search(rf"'{k}': <'([^']*)'>", meta) or [None, ""])[1]
        at = re.search(r"(\d+)[^\d]*$", get("Position"))
        title = (re.search(r"'xesam:title': <(['\"])(.*?)\1>", meta) or [None, None, ""])[2]
        out.append({"dest": d, "name": d.split(".")[3].lower(), "at": int(at[1]) / 1e6 if at else 0, "url": "" if "chrom" in d else f("xesam:url"), "title": title, "playing": "Playing" in get("PlaybackStatus")})
    return out

def pause_music():
    for d in set(re.findall(r"org\.mpris\.MediaPlayer2\.[\w.-]+", _bus("org.freedesktop.DBus", "org.freedesktop.DBus.ListNames"))):
        _bus(d, "org.mpris.MediaPlayer2.Player.Pause")
