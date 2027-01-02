"""Decides what to throw. Best guess first; pressing the shortcut again moves to the next one."""

import json, os, re, shutil, socket, sqlite3, struct, subprocess, sys, tempfile, threading, time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
from athena import HERE, boxed, data, programs

RUN = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "grab-throw"
MOST = 30  # files in one throw
# seconds a copy counts as "just copied"; and in another window, after which you have moved on
FRESH, SETTLED = (
    20,
    6,
)
MEDIA = (
    "youtube.com",
    "youtu.be",
    "open.spotify.com",
    "soundcloud.com",
    "jiosaavn.com",
    "gaana.com",
    "music.apple.com",
    "music.amazon.in",
    "music.amazon.com",
    "netflix.com",
    "primevideo.com",
    "hotstar.com",
    "vimeo.com",
    "twitch.tv",
)


def web(url):
    try:
        p = urlsplit((url or "").strip())
    except ValueError:
        return None
    return (
        url.strip()
        if p.scheme in ("http", "https") and p.netloc and not re.search(r"\s", url.strip())
        else None
    )


def is_media(url):
    h = (urlsplit(url).hostname or "").lower()
    return any(h == m or h.endswith("." + m) for m in MEDIA)


def short(s, n=34):
    s = (s or "").encode("ascii", "ignore").decode().strip()
    return s if len(s) <= n else s[: n - 3] + "..."


def bare(title):
    """Chrome's title without the count in front, which changes at any moment: "(434) YouTube"."""
    return re.sub(r"^\(\d+\+?\)\s*", "", title or "")


def link(url, title, kind=None, tab=None):
    return {
        "tab": tab,
        "kind": kind or ("song" if is_media(url) else "page"),
        "send": "link",
        "value": url,
        "label": short(title) or short(urlsplit(url).hostname),
    }


def shows(title, tab):
    """Whether a window's title belongs to this tab. An installed web app puts its own name in
    front: "Mail - Inbox (3)"."""
    a, b = bare(title), bare(tab.get("title"))
    return bool(b) and (
        a.startswith(b) or page_name(title).endswith(" - " + tab["title"]) or a.endswith(" - " + b)
    )


def page_name(title):
    """The page title inside a browser's window title."""
    return bare(re.sub(rf" [-\u2013\u2014] {BRAND}( [-\u2013\u2014] .*)?$", "", title or ""))


def names_in(title, home=Path.home()):
    """What the page may be called. Edge writes the other tabs and the profile behind it: "Page and
    2 more pages - Personal - Microsoft Edge". Only a profile it really has is taken off, else it
    could be another page."""
    n = page_name(title)
    out = [n] if n else []
    if re.search("Microsoft\u200b? Edge$", title or ""):
        try:
            mine = {
                p.get("name")
                for top in (".config", ".var/app/com.microsoft.Edge/config")
                if (f := home / top / "microsoft-edge/Local State").exists()
                for p in json.loads(f.read_text())["profile"]["info_cache"].values()
            }
        except (OSError, ValueError, KeyError, AttributeError):
            mine = set()
        out += [
            re.sub(r" and \d+ more pages?$", "", n.removesuffix(f" - {p}"))
            for p in mine
            if p and n.endswith(f" - {p}")
        ]
    return out


# these say their address by themselves; browsers made with Chromium only when asked
FOX = r"firefox|librewolf|waterfox|floorp|^zen(-|$)|\.zen$|tor.browser"
BROWSERS = re.compile(
    rf"chrome|chromium|^crx_|brave|msedge|microsoft[-.]edge|vivaldi|^opera|epiphany|{FOX}"
)
BRAND = "(?:Google Chrome(?: Beta| Dev| Canary)?|Chromium|Mozilla Firefox|Firefox Nightly|Firefox Developer Edition|LibreWolf|Waterfox|Floorp|Zen Browser|Brave|Vivaldi|Opera|Microsoft\u200b? Edge)"


def is_browser(cls):
    return bool(BROWSERS.search(cls))


def is_fox(cls):
    return bool(re.search(FOX, cls))


def private(ctx, said):
    """A private, incognito or guest window, in any language: behind the browser's own name its
    window says something more."""
    title, name = ctx.get("title") or "", said.get("name") or ""
    if is_fox((ctx.get("wm_class") or "").lower()) and title:
        return not re.search(rf"(^|[-\u2013\u2014] ){BRAND}$", title)
    return any(
        re.search(
            rf"{BRAND}\s*[(\[][^()\[\]]+[)\]]$|[(\[ ]InPrivate[)\]]?( [-\u2013\u2014] {BRAND})?$", t
        )
        for t in (title, name)
    )


def from_window(ctx, said):
    """A browser without our add-on says its own address."""
    url, name = said.get("url") or "", page_name(ctx.get("title"))
    return (
        {"url": url, "title": name, "active": True, "focused": True}
        if name and (web(url) or url.startswith("file://"))
        else None
    )


def marked(item, said):
    """The words that are picked on the page, from a browser without our add-on. With it, the add-on
    looks for the place itself."""
    return (
        dict(item, words=" ".join(said["marked"].split())[:300])
        if item and item.get("send") == "link" and said.get("marked")
        else item
    )


PLACES = {
    "google[-.]chrome|^chrome": "google-chrome",
    "chromium": "chromium",
    "brave": "BraveSoftware/Brave-Browser",
    "edge": "microsoft-edge",
    "vivaldi": "vivaldi",
    "opera": "opera",
}


def from_history(title, home=Path.home(), cls=""):
    """The address of the page in front when the add-on is silent: the newest visit with exactly
    this title. Read on this laptop only.
    A private window is not in the history, so it is never found."""
    return next((t for n in names_in(title, home) if (t := visited(n, home, cls))), None)


def visited(name, home, cls):
    like, best = "%" + re.sub(r"([%_\\])", r"\\\1", name), None
    # only this browser's own, never what another one showed
    mine = [d for k, d in PLACES.items() if re.search(k, cls)] or (
        [] if is_fox(cls) else list(PLACES.values())
    )
    stores = [
        (h, "urls", "last_visit_time/1000000-11644473600")
        for d in mine
        for top in (
            ".config",
            "snap/chromium/common",
            "snap/*/current/.config",
            ".var/app/*/config",
        )
        for h in home.glob(f"{top}/{d}/*/History")
    ]
    if not cls or is_fox(cls):
        stores += [
            (h, "moz_places", "last_visit_date/1000000")
            for d in (
                ".mozilla/firefox",
                ".config/mozilla/firefox",  # a newer Firefox, if it found no .mozilla
                ".librewolf",
                "snap/firefox/common/.mozilla/firefox",
                "snap/firefox/common/.config/mozilla/firefox",
                ".var/app/org.mozilla.firefox/.mozilla/firefox",
                ".var/app/org.mozilla.firefox/config/mozilla/firefox",
                ".var/app/io.gitlab.librewolf-community/.librewolf",
            )
            for h in (home / d).glob("*/places.sqlite")
        ]
    for h, table, when in stores:
        try:
            db = sqlite3.connect(f"file:{h}?mode=ro&immutable=1", uri=True)
            for url, t, at in db.execute(
                f"select url, title, {when} from {table} where title like ? escape '\\' order by 3 desc limit 20",
                (like,),
            ):
                if (
                    bare(t) == name
                    and (web(url) or url.startswith("file://"))
                    and (not best or at > best[1])
                ):
                    best = (url, at)
                    break
            db.close()
        except sqlite3.Error:
            pass
    return {"url": best[0], "title": name, "active": True, "focused": True} if best else None


def seen(i, shot, said=None):
    """The page of a PDF in a viewer that doesn't tell it, from the picture of its window."""
    if said or not shot or i.get("send") != "files" or len(i["value"]) != 1:
        return said
    from athena import bring

    # the throw waits for it, and the file matters more
    return bring.leafed(i["value"][0], shot, patience=2.5) or None


def tabs_item(tab):
    """Several tabs that are picked in this window. Pages that only this laptop can show stay."""
    go = [
        t
        for t in tab.get("picked") or ()
        if web(t.get("url")) and not books(t["url"]) and web(lan(t["url"]))
    ][:60]
    return (
        {
            "tab": tab,
            "kind": "tabs",
            "send": "tabs",
            "value": [lan(t["url"]) for t in go],
            "tabs": go,
            "front": next((n for n, t in enumerate(go) if t["id"] == tab.get("id")), 0),
            "label": f"{len(go)} tabs",
            "title": f"{len(go)} tabs",
        }
        if len(go) > 1
        else None
    )


STEPS = {
    "pay",
    "payment",
    "payments",
    "checkout",
    "book",
    "booking",
    "bookings",
    "review",
    "traveller",
    "travellers",
    "traveler",
    "travelers",
    "passenger",
    "passengers",
    "paxinfo",
    "psgninput",
}


def books(url):
    """A step of booking or paying on a site for trips and tickets: names, seats and cards stand
    there, and another device couldn't go on with it anyway."""
    u = urlsplit(url or "")
    h = (u.hostname or "").lower()
    on = lambda s: h == s or h.endswith("." + s)
    return any(a.get("books") and any(on(s) for s in a.get("sites", ())) for a in KNOWN) and (
        h.split(".")[0] in ("pay", "payment", "payments", "secure")
        or bool(STEPS & set(u.path.lower().split("/")))
    )


def page(tab, players=(), shot=None):
    """A tab is a link, or the file itself when Chrome shows one from this laptop."""
    if books(tab["url"]):
        return {
            "kind": "private window",
            "send": "none",
            "value": ["private"],
            "label": "",
            "why": "This is a step of a booking or payment, so it stays on the laptop.",
        }
    if several := tabs_item(tab):
        return several
    if tab["url"].startswith("file://"):
        i = file_item("open file", [unquote(urlsplit(tab["url"]).path)])
        return i and dict(i, tab=tab, address=tab["url"], page=seen(i, shot))
    url = lan(tab["url"])
    return url and dict(
        link(at_moment(url, tab.get("title") or "", players), tab.get("title"), tab=tab),
        title=bare(tab.get("title")),
        address=tab["url"],
        **(
            {"chat": tab["chat"]}
            if any((tab.get("chat") or {}).get(k) for k in ("name", "id"))
            else {}
        ),
    )


# One list for the laptop and the phone, in the phone app's folder: docs/apps.md says how to add
# one.
PUBLIC = json.loads(data("apps/apps.json").read_text())
MINE = Path(
    os.environ.get("ATHENA_APPS")
    or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "grab-throw/apps.json"
)


def merged(public, f):
    """The public list with your own apps over it. An entry for an app that is there already changes
    only the fields it names. What can't be used is left out, and a line says so."""
    try:
        mine = json.loads(f.read_text())
    except FileNotFoundError:
        return public
    except (OSError, ValueError) as e:
        print(f"Your own apps are left out, {f} can't be read: {e}", file=sys.stderr)
        return public
    from athena import check_apps

    if not isinstance(mine, list):
        print(f"Your own apps are left out, {f} is not a list", file=sys.stderr)
        return public
    out, new = list(public), []
    for a in mine:
        try:
            bad = check_apps.check([a])
        except Exception as e:
            bad = [repr(e)]  # whatever a hand-written file holds, the throw goes on
        if bad:
            print(f"One of your own apps is left out: {'; '.join(bad)}", file=sys.stderr)
            continue
        i = next((i for i, b in enumerate(out) if set(a["android"]) & set(b["android"])), None)
        if i is None:
            new.append(a)
            continue
        b = out[i]
        out[i] = {
            **b,
            **a,
            **{
                k: list(dict.fromkeys(a.get(k, []) + b.get(k, [])))
                for k in ("android", "sites", "laptop")
                if k in a or k in b
            },
        }
        if b.get("private"):
            out[i]["private"] = True  # a bank stays a bank
    return new + out


KNOWN = merged(PUBLIC, MINE)


def inside(ctx, how=""):
    """What the app in front says it shows, whatever app it is. how: see front.py."""
    try:
        return json.loads(
            subprocess.run(
                [
                    "/usr/bin/python3",
                    str(HERE),
                    "front.py",
                    str(int(ctx.get("pid") or 0)),
                    ctx.get("title") or "",
                    ctx.get("wm_class") or "",
                    how,
                    ctx.get("app_id") or "",
                ],
                capture_output=True,
                text=True,
                timeout=3,
            ).stdout
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


def text_file(text, name, end=".txt"):
    """Text goes as a file, so it opens on the S26 instead of only being copied. Only this throw's
    is kept."""
    box = RUN / "text"
    box.mkdir(mode=0o700, parents=True, exist_ok=True)
    for old in box.iterdir():
        old.unlink(missing_ok=True)
    f = box / (
        (
            re.sub(r"[/\x00-\x1f]" if not end else r"[^\w .-]", "", name or "").strip(". ")[
                : 80 if not end else 40
            ]
            or "Text"
        )
        + end
    )
    f.touch(0o600)
    f.write_text(text)
    return str(f)


def lan(url, ip=None):
    """A page served by this laptop (localhost) opens on the S26 through the laptop's own address,
    if it listens there."""
    p = urlsplit(url)
    if p.hostname not in ("localhost", "127.0.0.1", "0.0.0.0"):
        return url
    try:
        if not ip:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 9))
                ip = s.getsockname()[0]
        port = p.port or (443 if p.scheme == "https" else 80)
        socket.create_connection((ip, port), 0.4).close()
        return p._replace(netloc=f"{ip}:{port}").geturl()
    except OSError:
        return None


def at_moment(url, title, players):
    """A YouTube video goes on where it was."""
    if not re.match(r"https://(www\.|m\.)?youtube\.com/watch\?", url):
        return url
    for p in players:
        if p.get("at", 0) > 5 and p.get("title") and bare(title).startswith(p["title"]):
            return re.sub(r"&t=[^&#]*", "", url).split("#")[0] + f"&t={int(p['at'])}s"
    return url


def moment(path, players, cls=""):
    """Seconds into a video or song that is a file here."""
    name = os.path.basename(path)
    return next(
        (
            p["at"]
            for p in players
            if p.get("at")
            and (
                not p.get("url")
                and not p.get("title")
                and p.get("name", "-") in cls
                or os.path.basename(unquote(urlsplit(p.get("url") or "").path)) == name
                or p.get("title") in (name, Path(name).stem)
            )
        ),
        0,
    )


EDITORS = r" - (Visual Studio Code(?: - Insiders)?|VSCodium|Code - OSS|Cursor|Windsurf)"


def unsaved(title):
    """Editors mark a file with changes that are not on the disk: "\u25cf a.py", "*a.txt", "a.txt* -
    Kate", "a.txt + (~/x) - VIM"."""
    return bool(
        re.match(r"\s*[\u25cf\u2022*]", title)
        or re.search(
            r"\S ?\*( [-\u2013\u2014(\[]|$)|\S \+ \(|[\[(](modified|changed|\+)[\])]", title, re.I
        )
    )


at_home = lambda path: path  # Windows writes paths another way in an address


def code_file(ctx, home=Path.home() / ".config"):
    """The file open in VS Code or an editor made from it, found by the file and folder names in its
    title. The editor itself stays open."""
    title = re.sub(r"^[\u25cf\u2022*]\s*", "", ctx.get("title") or "")
    app = re.search(EDITORS, title)
    if not app:
        return None
    own = home / {
        "Visual Studio Code": "Code",
        "Visual Studio Code - Insiders": "Code - Insiders",
    }.get(app[1], app[1])
    if not own.is_dir():
        own = next(iter(Path.home().glob(f".var/app/*/config/{own.name}")), own)  # from Flathub
    try:
        own = Path(
            re.search(
                r"--user-data-dir[=\0](.+?)(?= --|\0|$)",
                Path(f"/proc/{int(ctx.get('pid') or 0)}/cmdline")
                .read_bytes()
                .decode(errors="ignore"),
            )[1]
        )
    except (OSError, ValueError, TypeError):
        pass
    m = re.match(r"(.+?)(?: - (.+))?$", title[: app.start()])
    here = lambda u: (
        at_home(unquote(urlsplit(u or "").path)) if (u or "").startswith("file://") else ""
    )

    def asked(store, key):
        try:
            with sqlite3.connect(f"file:{store}?mode=ro", uri=True) as db:
                r = db.execute("select value from ItemTable where key=?", (key,)).fetchone()
            return json.loads(r[0]) if r else None
        except (sqlite3.Error, ValueError):
            return None

    old = (
        asked(own / "User/globalStorage/state.vscdb", "history.recentlyOpenedPathsList") or {}
    ).get("entries") or []
    name, folder = m[1], m[2]
    kept = notes(own)
    if folder and "[" in folder:
        return None  # on another machine
    if folder and not any(
        os.path.basename(here(e.get("folderUri")).rstrip("/\\")) == folder.split(" (")[0]
        for e in old
    ):
        folder = folder.split(" - ")[0]  # the name of a profile stands behind it
    many = False
    paths = [
        p
        for p in kept
        if os.path.basename(p) == name
        and (not folder or f"/{folder.split(' (')[0]}/" in p.replace("\\", "/"))
    ]
    if not folder:
        paths += [p for p in (here(e.get("fileUri")) for e in old) if os.path.basename(p) == name]
    else:
        for d in (here(e.get("folderUri")) for e in old):
            if not d or os.path.basename(d.rstrip("/")) != folder.split(" (")[0]:
                continue
            for n, (at, dirs, files) in enumerate(os.walk(d)):
                dirs[:] = [
                    x for x in dirs if x not in (".git", "node_modules", "build", "venv", ".venv")
                ]
                if name in files:
                    paths.append(os.path.join(at, name))
                if n > 3000:
                    break
        # index.js is in many folders: the one this folder's window had open last
        if many := len(set(paths)) > 1:
            for w in (own / "User/workspaceStorage").glob("*/workspace.json"):
                try:
                    d = here(json.loads(w.read_text()).get("folder"))
                except (OSError, ValueError):
                    continue
                if os.path.basename(d.rstrip("/")) == folder.split(" (")[0]:
                    last = [
                        here(
                            (
                                (e.get("editor") or {}).get("resource")
                                if isinstance((e.get("editor") or {}).get("resource"), str)
                                else ""
                            )
                        )
                        for e in asked(w.with_name("state.vscdb"), "history.entries") or []
                    ]
                    paths = [p for p in last if p in paths][:1] or paths
    paths = list(dict.fromkeys(p for p in paths if os.path.isfile(p)))
    if unsaved(ctx.get("title") or "") and (
        new := [t for p, t in kept.items() if p in paths]
        or [t for p, t in kept.items() if p == name]
    ):
        return (
            dict(file_item("open file", [text_file(new[0], name, "")]), stay=True)
            if len(new) == 1
            else None
        )
    if len(paths) != 1:
        return None
    # the editor writes down what is open only once a minute
    return dict(
        file_item("open file", paths),
        stay=True,
        line=programs.line(own, paths[0], here),
        old=unsaved(ctx.get("title") or ""),
        **(
            {
                "say": "This folder has several files called %s. {phone} got the one in %s."
                % tuple(
                    x.replace("{", "{{").replace("}", "}}")
                    for x in (name, os.path.basename(os.path.dirname(paths[0])))
                )
            }
            if many
            else {}
        ),
    )


def notes(own):
    """What the editor keeps of files with unsaved changes: {path, or the name of a new file: text}.
    The first line of each says whose it is."""
    out = {}
    for f in own.glob("Backups/*/*/*"):
        try:
            head, _, text = f.read_text().partition("\n")
            u = urlsplit(head.split(" {")[0])
            if u.scheme in ("file", "untitled"):
                out[at_home(unquote(u.path)) if u.scheme == "file" else unquote(u.path)] = text
        except (OSError, ValueError):
            pass
    return out


BIGGEST, ZIPS = 2_000_000_000, Path.home() / ".cache/grab-throw"  # largest folder to zip, and where


class TooBig(ValueError):
    pass


def zipped(folder):
    """A folder can't be sent as it is, so it goes as a zip. Old zips are cleared a day later."""
    ZIPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    for old in ZIPS.glob("zip-*"):
        if time.time() - old.stat().st_mtime > 86400:
            shutil.rmtree(old, ignore_errors=True)
    size = sum(f.stat().st_size for f in Path(folder).rglob("*") if f.is_file())
    if size > BIGGEST:
        raise TooBig(
            f"That folder is too big to throw ({size / 1e9:.1f} GB, most is {BIGGEST / 1e9:.0f} GB)."
        )
    d = Path(os.path.abspath(folder))
    to = tempfile.mkdtemp(prefix="zip-", dir=ZIPS)
    try:
        return shutil.make_archive(to + "/" + d.name, "zip", d.parent, d.name)
    except BaseException:
        shutil.rmtree(to, ignore_errors=True)
        raise  # half a zip is no use to anyone


def file_item(kind, files):
    """Files go as they are; folders are zipped when sent."""
    asked, files = len(files), [f for f in files if os.path.isfile(f) or os.path.isdir(f)]
    if not files:
        return None
    # never send only part of it
    no = lambda why: {
        "kind": kind,
        "send": "none",
        "value": files,
        "label": "",
        "why": why,
    }
    if len(files) < asked:
        return no("Some of these files are gone by now. Select them again.")
    if any(not os.access(f, os.R_OK) for f in files):
        return no(
            "This file belongs to another user, so it can't be read."
            if asked == 1
            else "One of these files can't be read."
        )
    if len(files) > MOST:
        return {
            "kind": kind,
            "send": "none",
            "value": files,
            "label": "",
            "why": f"{len(files)} files is too many at once (most: {MOST}). Put them in a folder and throw the folder.",
        }
    return {
        "kind": kind,
        "send": "files",
        "value": files,
        "label": short(os.path.basename(files[0]))
        + (f" +{len(files) - 1}" if len(files) > 1 else ""),
    }


# not nemo-desktop, nor the emulator called dolphin-emu
MANAGERS = re.compile(r"nautilus|(^|\.)(nemo|caja|thunar|dolphin|pcmanfm(-qt)?)$")


def selected_item(ctx):
    """What is selected in the window of a file manager in front."""
    cls = (ctx.get("wm_class") or "").lower()
    if not MANAGERS.search(cls):
        return None
    try:
        r = json.loads(
            subprocess.run(
                [
                    "/usr/bin/python3",
                    str(HERE),
                    "selected.py",
                    ctx.get("title") or "",
                    str(int(ctx.get("pid") or 0)),
                    cls,
                ],
                capture_output=True,
                text=True,
                timeout=4,
            ).stdout
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    item = file_item("selected file", r["paths"]) or folder_item(r.get("folder"))
    if r["missing"]:  # never send only part of a selection
        return {
            "kind": "selected file",
            "send": "none",
            "value": ["missing"],
            "label": "",
            "why": "Couldn't read every selected file. Press Ctrl+C on them, then Win+G.",
        }
    return item


def folder_item(path, most=200_000_000, files=500):
    """Nothing is selected, so it is the open folder. Not the whole home folder, a disk or something
    huge: then it is just the Files app."""
    if (
        not path
        or not os.path.isdir(path)
        or path.startswith(SYSTEM)
        or "/." in path
        or os.path.ismount(path)
        or Path(path) in (Path.home(), *Path.home().parents)
        or Path(path).parent == Path.home()
        and os.path.basename(path)
        in ("Desktop", "Documents", "Downloads", "Music", "Pictures", "Videos", "snap")
    ):
        return None
    size = n = 0
    end = time.monotonic() + 0.5
    for at, _, names in os.walk(path):
        for f in names:
            n += 1
            try:
                size += os.path.getsize(os.path.join(at, f))
            except OSError:
                pass
        if n > files or size > most or time.monotonic() > end:
            return None
    i = n and file_item("open folder", [path])
    return dict(i, stay=True) if i else None


def clip_item(ctx):
    uris = ctx.get("clip_uris") or []
    t = (ctx.get("clip_text") or "").strip().splitlines()
    if t and t[0] in (
        "x-special/nautilus-clipboard",
        "x-special/gnome-copied-files",
        "copy",
        "cut",
    ):
        uris = uris or t  # files copied on the desktop
    files = file_item(
        "copied file", [unquote(urlsplit(u).path) for u in uris if u.startswith("file://")]
    )
    if files:
        return files
    if ctx.get("clip_image") and os.path.isfile(ctx["clip_image"]):
        return {
            "kind": "copied picture",
            "send": "files",
            "value": [ctx["clip_image"]],
            "label": "",
        }
    t = ctx.get("clip_text")
    if not t or not t.strip():
        return None
    if web(t):
        return dict(link(t.strip(), ""), kind="copied link")
    return {
        "kind": "copied text",
        "send": "text",
        "value": t[:100000],
        "label": f"{len(t)} characters",
    }


# never something of the system; a USB stick or a network folder is fine
SYSTEM = tuple(
    f"/{d}/" for d in "bin boot dev etc lib lib32 lib64 opt proc root sbin snap sys usr var".split()
)
SHOWN = tuple(
    ".pdf .epub .djvu .cbz .doc .docx .odt .rtf .xls .xlsx .ods .csv .ppt .pptx .odp .jpg .jpeg .png .gif .webp .heic .tif .tiff .svg .mp4 .mkv .webm .avi .mov .m4v .mpg .mpeg .ts .mp3 .m4a .flac .ogg .opus .wav .aac".split()
)
PLAYS = SHOWN[SHOWN.index(".mp4") :]  # films and songs


def spans(title):
    """Every part of a title that could be a file's name: "a - b.txt (~/x) - Editor" holds "a -
    b.txt" and "b.txt"."""
    bits = re.split(
        r"( [-\u2013\u2014|:\u00b7] |: | \(|\) ?|\[|\]| ?\+ |\* ?|[\u201c\u201d\u25cf\u2022\"] ?)",
        title,
    )[:41]
    return {
        "".join(bits[i:j]).strip()
        for i in range(0, len(bits), 2)
        for j in range(i + 1, len(bits) + 1, 2)
    } - {""}


def open_document(ctx, sure=False):
    """The file shown in the front window (PDF, photo, video, document), matched by its name in the
    title. sure: only when the title tells the whole path.
    Every find has a rank, so what the app itself holds open beats a file of the same name somewhere
    else."""
    title, found = programs.drawing(ctx.get("title") or ""), {}
    parts = spans(title)
    names = {p for p in parts if re.search(r"\.\w{1,8}$", p)}

    def look(path, rank, when="", app=True):
        name = os.path.basename(path)
        stem = os.path.splitext(name)[0]
        exact = name in parts
        fits = (
            exact
            or app
            and len(stem) > 1
            and stem in parts
            and "." in name
            or rank > 2
            and len(stem) > 3
            and "." in name
            and "/." not in path
            and name in title
        )
        if (
            fits
            and os.path.isfile(path)
            and os.access(path, os.R_OK)
            and (not path.startswith(SYSTEM) or rank > 2 and exact and "." in name)
        ):
            found[path] = max(found.get(path, ()), (exact, rank, len(name), when))

    where = re.search(r"\((~?/[^()]*)\)", title)  # "notes.md (~/code) - Text Editor"
    for p in spans(title[: where.start()]) if where else ():
        look(os.path.join(os.path.expanduser(where[1]), p), 9)
    for p in parts:
        if re.match(r"~?/.*\w", p):
            full = os.path.expanduser(p)
            parts = parts | {os.path.basename(full)}
            look(full, 9)
    if sure or found:
        return best_file(found)
    held, given, cwd = [], [], "/"
    try:
        for fd in os.scandir(f"/proc/{int(ctx.get('pid') or 0)}/fd"):
            try:
                held.append(os.readlink(fd.path))
            except OSError:
                pass
    except (OSError, ValueError):
        pass
    try:
        cwd = os.readlink(f"/proc/{int(ctx.get('pid') or 0)}/cwd")
        for arg in Path(f"/proc/{int(ctx.get('pid') or 0)}/cmdline").read_bytes().split(b"\0")[1:]:
            a = arg.decode(errors="ignore")
            a and given.append(
                os.path.normpath(
                    os.path.join(cwd, unquote(urlsplit(a).path) if a.startswith("file://") else a)
                )
            )
    except (OSError, ValueError):
        pass
    for p in held:
        look(p, 6)
    for p in given:
        look(p, 5)
    near = {
        p if os.path.isdir(p) else os.path.dirname(p)
        for p in given + held
        if p.startswith("/") and not p.startswith(("/dev", "/proc", *SYSTEM))
    }
    for d in near:  # the next picture in the same folder
        for n in names:
            look(os.path.join(d, n), 4)
    try:
        me = {
            re.sub(r"\W", "", x or "").lower()
            for x in (
                ctx.get("app"),
                ctx.get("wm_class"),
                (ctx.get("wm_class") or "").split(".")[-1],
            )
        } - {""}
        for b in (
            ET.parse(
                Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
                / "recently-used.xbel"
            )
            .getroot()
            .iter("bookmark")
        ):
            u = b.get("href", "")
            if u.startswith("file://"):
                look(
                    unquote(urlsplit(u).path),
                    2,
                    b.get("modified") or "",
                    any(
                        re.sub(r"\W", "", a.get("name") or "").lower() in me
                        for a in b.iter()
                        if a.tag.endswith("}application")
                    ),
                )
    except (OSError, ET.ParseError):
        pass
    if not found and not names:  # a film with its own title: the one such file the app has open
        one = {
            p
            for p in held
            if p.lower().endswith(SHOWN)
            and not p.startswith(SYSTEM)
            and "/." not in p
            and os.path.isfile(p)
        }
        if len(one) == 1:
            found[one.pop()] = (False, 3, 0, "")
    if not found and names:  # nobody remembers it, so search the usual folders for a second
        end = time.monotonic() + 1
        late = False
        for top in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music", "code", ""):
            for at, dirs, files in os.walk(Path.home() / top):
                dirs[:] = [
                    d
                    for d in dirs
                    if not d.startswith(".") and d not in ("node_modules", "build", "venv", "snap")
                ]
                for f in names.intersection(files):
                    look(os.path.join(at, f), 1)
                if late := time.monotonic() > end:
                    break
            if late:
                break
        # the title names its project too
        of = [p for p in found if parts & set(Path(p).parts[:-1])]
        found = {p: found[p] for p in (of or found)}
        if len(found) > 1:
            return None  # several with this name: a picture is better than the wrong file
    return best_file(found)


def best_file(found):
    return file_item("open file", [max(found, key=found.get)]) if found else None


def real_site(url, entry):
    """An app's page may be an address that only means something inside the app, such as
    xpui.app.spotify.com."""
    host = (urlsplit(url).hostname or "").lower()
    if entry:
        return any(
            host == s.split("/")[0] or host.endswith("." + s.split("/")[0])
            for s in entry.get("sites", ())
        )
    if host in ("localhost", "127.0.0.1", "0.0.0.0"):
        return True
    found = []
    t = threading.Thread(
        target=lambda: found.append(attempt(socket.getaddrinfo, host, 443)), daemon=True
    )
    t.start()
    t.join(0.7)
    return bool(found and found[0])


def differs(path, text):
    """Whether an editor shows something else than the file on the disk."""
    if (
        not text.strip()
        or path.lower().endswith((".html", ".htm"))
        or os.path.getsize(path) > 2_000_000
    ):
        return False
    try:
        disk = Path(path).read_text()
    except (OSError, ValueError):
        return False  # not a text, such as a PDF
    even = lambda t: [l.rstrip() for l in t.strip().splitlines()]
    return "\0" not in disk and even(disk) != even(text)


def phone_app(cls):
    return next(
        (
            a
            for a in KNOWN
            if any(re.search(rf"(^|[^a-z]){re.escape(k)}", cls) for k in a.get("laptop", ()))
        ),
        None,
    )


# their calls go on by the meeting's own address, or stay
TALKS_THERE = {
    "Discord",
    "Slack",
    "Teams",
}
SECRETS = r"seahorse|keepass|1password|bitwarden|proton-?pass|enpass|authenticator"


def attempt(f, *a, **k):
    """One source that fails, such as a full disk or an odd answer, must not hide the others."""
    try:
        return f(*a, **k)
    except Exception as e:
        print("skipped", f.__name__, repr(e), flush=True)


def in_title(known, title):
    """The address of what is open, from the title of a window, for an app that has its own
    addresses for that: "window" in apps.json."""
    pattern, to = known.get("window") or (None, "")
    m = pattern and re.match(pattern, title)
    return m and re.sub(r"\$(\d)", lambda n: quote(m[int(n[1])], safe=""), to)


def from_app(ctx, players, cls, title, add):
    """Any app that is not a browser, best first: its page, its file, its song, its text, the same
    app on the phone."""
    safe = phone_app(cls) or {}
    # a password manager: no picture, no text, not its file; only the same app opens
    if safe.get("private") or re.search(SECRETS, cls):
        if safe.get("android"):
            add(
                {
                    "kind": "app",
                    "send": "app",
                    "value": " ".join(safe["android"]),
                    "store": safe.get("store", True),
                    "name": safe["name"],
                    "label": safe["name"],
                    "secret": True,
                    "stay": True,
                }
            )
        else:
            add(
                {
                    "kind": "private window",
                    "send": "none",
                    "value": ["private"],
                    "label": "",
                    "why": "This app keeps your passwords, so it stays on the laptop.",
                }
            )
        return
    add(attempt(call_in, ctx, safe))
    title = programs.drawing(title)
    code = attempt(code_file, ctx)
    said = inside(ctx, "" if re.search(EDITORS, title) else "wake")
    # a code editor would ask whether you use a screen reader
    url, term = (
        said.get("url") or "",
        said.get("terminal"),
    )
    entry = phone_app(cls)
    known = entry or {}
    if said.get("locked"):
        add(
            {
                "kind": "private window",
                "send": "none",
                "value": ["private"],
                "label": "",
                "why": "This note is locked, so it stays on the laptop.",
            }
        )
        return
    if there := in_title(known, title):
        add(
            {
                "kind": "app",
                "send": "link",
                "value": there,
                "title": title.rsplit(" - ", 2)[0],
                "label": short(title.rsplit(" - ", 2)[0]),
                "name": known["name"],
            }
        )
    if web(url) and real_site(url, entry) and lan(url):
        add(dict(link(lan(url), title), kind="page in app"))
    path = unquote(urlsplit(url).path) if url.startswith("file://") else ""
    doc = (
        code
        or said.get("file")
        and file_item("open file", [said["file"]])
        or path
        and not path.startswith(SYSTEM)
        and not re.search(r"/\.|\.asar|/resources/", path)
        and file_item("open file", [path])
        or not said.get("subject")
        and attempt(open_document, ctx, bool(term))
    )
    text = said.get("text") or ""
    if doc and doc["send"] == "files":
        # many editors don't say in the title that something is not saved
        newer = not code and not term and not said.get("cut") and differs(doc["value"][0], text)
        if newer:
            # what is on the screen goes
            doc = dict(
                file_item("open file", [text_file(text, os.path.basename(doc["value"][0]), "")]),
                stay=True,
            )
        elif not code and unsaved(title):
            doc = dict(doc, stay=True, old=not text.strip() or term or said.get("cut"))
        if term or (said.get("tabs") or 0) > 1:
            doc = dict(doc, stay=True)  # its other tabs stay
        elif not code and said.get("undo") and not text.strip():
            doc = dict(
                doc,
                stay=True,
                say="If you changed it after the last save, {phone} got the saved file without those changes.",
            )
        if doc.pop("old", None):
            doc["say"] = (
                "The changes you haven't saved yet are only on the laptop. {phone} got the saved file."
            )
        doc = dict(
            doc,
            at=moment(doc["value"][0], players, cls),
            page=seen(doc, ctx.get("shot"), said.get("page")),
        )
        doc = programs.place(
            doc, {**said, "line": doc.pop("line", None) if code else said.get("line")}
        )
    add(doc)
    for p in players:
        if p.get("name") and p["name"] in cls:
            if (p.get("url") or "").startswith("file://"):
                i = file_item("open file", [unquote(urlsplit(p["url"]).path)])
                # a music library stays open, silent
                add(i and dict(i, at=p.get("at") or 0, stay=True, pause=True))
            elif web(p.get("url")):
                add(dict(link(p["url"], p.get("title"), "song"), player=p.get("dest")))
    text = (said.get("selected") or text).strip()
    name = next(
        (
            n
            for n in (ctx.get("app"), said.get("app"), title.split(" - ")[-1])
            if n and not re.search(r"[_.]\w*\d|\w\.\w+\.", n)
        ),
        (ctx.get("wm_class") or "").split(".")[-1],
    )
    words = (
        len(text) > 1
        and {
            "kind": "text",
            "send": "files",
            "value": [
                text_file(
                    text,
                    re.sub(r" [-\u2013\u2014] [^-\u2013\u2014]*$", "", said.get("subject") or title)
                    if said.get("mail") or said.get("subject")
                    else said.get("app") or title,
                )
            ],
            "label": short(
                said.get("subject") or title
                if said.get("mail") or said.get("subject")
                else said.get("app") or title
            ),
            **(
                {"say": "The text was too long, so {phone} got its beginning."}
                if said.get("cut")
                else {}
            ),
        }
        if not doc
        else None
    )
    if words and (said.get("mail") or said.get("subject") or term or not entry):
        add(words)
    if not entry and said.get("tool") and ctx.get("shot"):
        return  # a tool of this laptop: the phone has nothing like it, so it gets the picture
    # only an app that shows the same on both sides closes here
    add(
        {
            "kind": "app",
            "send": "app",
            "value": " ".join(known.get("android", ())),
            "store": known.get("store", True),
            "name": known.get("name") or name,
            "label": short(name),
            "shot": ctx.get("shot"),
            "stay": not entry or bool(known.get("stays")),
            **({"say": left} if (left := programs.chat_left(known)) else {}),
        }
    )
    if words:
        add(words)


def unasked(ctx):
    """The picture for an app that doesn't answer in time. Never of a browser or a password app: it
    could be private, and nobody said it isn't."""
    cls = (ctx.get("wm_class") or "").lower()
    return (
        None
        if is_browser(cls) or re.search(SECRETS, cls) or (phone_app(cls) or {}).get("private")
        else picture_of(ctx)
    )


def picture_of(ctx):
    return (
        {"kind": "screenshot", "send": "files", "value": [ctx["shot"]], "label": ""}
        if ctx.get("shot") and os.path.isfile(ctx["shot"])
        else None
    )


def call_in(ctx, app, tab=None):
    """The call that runs in the program in front. It goes to the phone as it is, see talk.py."""
    from athena import talk

    if (
        not app
        or not app.get("chat")
        or app["name"] in TALKS_THERE
        or not talk.running(ctx.get("pid"))
    ):
        return None
    return {
        "kind": "call",
        "tab": tab,
        "send": "link",
        "value": talk.door_for(app["name"]),
        "title": app["name"],
        "label": f"{app['name']} call",
        "stay": True,
    }


def choices(ctx, tabs, players, thrown_copy=None):
    """ctx: from the desktop add-on. tabs: active/audible Chrome tabs. players: Spotify and
    similar."""
    out, seen = [], set()

    def add(i):
        key = i and json.dumps(i["value"])
        if i and key not in seen:
            seen.add(key)
            out.append(i)

    clip, picture = attempt(clip_item, ctx), picture_of(ctx)
    # there: how long the window in front has been in front. One opened by accident doesn't matter
    age, there = (
        ctx.get("clip_age"),
        ctx.get("front_age"),
    )
    fresh = (
        clip
        and age is not None
        and age <= FRESH
        and not (there is not None and SETTLED <= there < age)
        and not (thrown_copy and ctx.get("copy_id") == thrown_copy)
    )
    add(attempt(selected_item, ctx))  # files picked in the front window beat a copy
    if fresh:
        add(clip)
    if out:
        return out  # only the first one is thrown, and asking an app takes a moment
    cls, title = (ctx.get("wm_class") or "").lower(), ctx.get("title") or ""
    if cls == "in.grabthrow.book":
        from athena import booklet  # the open notebook goes over as a notebook, not as its PDF

        at = booklet.say(do="where") or {}
        if at.get("open") and at.get("folder"):
            name = os.path.basename(at["folder"])
            add(
                {
                    "kind": "notebook",
                    "send": "link",
                    "value": f"athena:notes/{quote(name, safe='')}/{next((n for n in at.get('shown') or () if n), 1)}/{at.get('kind') or 'Photo'}",
                    "title": "Notes",
                    "label": "Notes",
                }
            )
    if is_browser(cls):
        ok = lambda u: web(u) or (u or "").startswith("file://")
        # another browser's tabs say nothing about this one. Who started Firefox's can't always be
        # seen, so there only the title counts
        act = [
            t
            for t in tabs
            if t.get("active")
            and ok(t.get("url"))
            and is_fox(cls) == bool(t.get("fox"))
            and (
                t.get("fox")
                or not t.get("browser")
                or not ctx.get("pid")
                or ctx["pid"] in t["browser"]
            )
        ]
        said = inside(ctx, "name" if act and not is_fox(cls) else "wake")
        if private(ctx, said):
            add(
                {
                    "kind": "private window",
                    "send": "none",
                    "value": ["private"],
                    "label": "",
                    "why": "This is a private window, so it stays on the laptop.",
                }
            )
            return out
        # for the diary
        ctx["chrome"] = {
            "tabs": len(tabs),
            "front": sum(bool(t.get("focused")) for t in tabs),
            "this": len(act),
            "title": any(shows(title, t) for t in act),
            "installed": any(installed(cls, t) for t in act),
        }
        hit = (
            [
                t
                for t in sorted(act, key=lambda t: not t.get("focused"))
                if (
                    page_name(title) == bare(t.get("title"))
                    if t.get("fox")
                    else shows(title, t) or installed(cls, t)
                )
            ]
            or [t for t in [from_window(ctx, said) or attempt(from_history, title, cls=cls)] if t]
            or [t for t in act if t.get("focused") and not t.get("fox")]
        )
        if hit:
            add(
                attempt(
                    call_in,
                    ctx,
                    next(
                        (
                            a
                            for a in KNOWN
                            if a.get("chat")
                            and urlsplit(a["chat"]).netloc
                            == urlsplit(hit[0].get("url") or "").netloc
                        ),
                        None,
                    ),
                    hit[0],
                )
            )
            add(attempt(marked, attempt(page, hit[0], players, ctx.get("shot")), said))
        if out and out[-1]["kind"] == "private window":
            return out  # no picture of it either
        add(picture)  # what you see beats a song in some other tab
    elif cls or title:
        attempt(from_app, ctx, players, cls, title, add)
        add(picture)
    # the desktop could not say what is in front
    elif not (ctx.get("fresh") and ctx.get("windows") == []):
        for t in tabs:
            if t.get("active") and t.get("focused") and web(t.get("url")):
                add(link(t["url"], t.get("title"), tab=t))
    songs = [p for p in players if web(p.get("url"))]
    for t in tabs:
        if t.get("audible") and web(t.get("url")) and is_media(t["url"]):
            add(link(t["url"], t.get("title"), "song", t))
    for p in songs:
        if p.get("playing"):
            add(dict(link(p["url"], p.get("title"), "song"), player=p.get("dest")))
    add(picture)
    if not fresh:
        add(clip)
    return out


def chrome_ask(sock, wait=6, **order):
    """One order for the Chrome behind this socket, and its answer."""
    try:
        with socket.socket(socket.AF_UNIX) as c:
            c.settimeout(wait)
            c.connect(sock)
            c.sendall(json.dumps(order, ensure_ascii=False).encode())
            data = b""
            while part := c.recv(65536):
                data += part
            said = json.loads(data or b"{}")
            return said if isinstance(said, dict) else {}
    except (OSError, ValueError):
        return {}


def chrome_do(sock, **order):
    """Lift, put back or close one tab, in the Chrome that owns it."""
    return bool(chrome_ask(sock, **order).get("ok"))


def close_tab(tab, url):
    """Closes the tab that was thrown. Some pages change their own address all the time, such as a
    map; the add-on only closes the address it is told, so then it is asked again."""
    if chrome_do(tab["sock"], do="close", id=tab["id"], url=url):
        return True
    chrome_do(tab["sock"], do="back", id=tab["id"])
    now = next(
        (t["url"] for t in chrome_tabs() if t.get("id") == tab["id"] and t["sock"] == tab["sock"]),
        None,
    )
    if not now or now == url or urlsplit(now)[:2] != urlsplit(url)[:2]:
        return False  # it is gone, or it asks about unsaved work, or it is another site by now
    return chrome_do(tab["sock"], do="close", id=tab["id"], url=now)


def close_tabs(tab, tabs):
    """Every one that was thrown, and none that was opened since."""
    return all([close_tab(dict(t, sock=tab["sock"]), t["url"]) for t in tabs])


def web_app(cls):
    return bool(
        re.match(r"(chrome|msedge|brave|vivaldi|opera)-[a-p]{32}-|crx_[a-p]{32}", cls or "", re.I)
    )


def installed(cls, tab):
    """The page of an installed web app in front. Its window has the app's name, whatever the page
    calls itself: "WhatsApp Web" and "web.whatsapp.com"."""
    return (
        web_app(cls)
        and bool(tab.get("focused") and tab.get("alone"))
        and tab.get("app") is not False
    )


def tab_again(tab, url, pid=None):
    """Chrome was too busy to answer when the page was grabbed. By now the phone has it, so ask once
    more which tab it was. Only a sure answer counts: one single tab in front with this address."""
    hit = [
        t
        for t in chrome_tabs()
        if t.get("active")
        and "id" in t
        and t.get("url") == url
        and (not pid or not t.get("browser") or t.get("fox") or pid in t["browser"])
    ]
    return hit[0] if len(hit) == 1 else tab


def parents(pid, most=4):
    """The programs that started this one; the browser is among them."""
    out = []
    try:
        while pid > 1 and len(out) < most:
            pid = int(
                re.search(r"^PPid:\s*(\d+)", Path(f"/proc/{pid}/status").read_text(), re.M)[1]
            )
            out.append(pid)
    except (OSError, TypeError):
        pass
    return [p for p in out if p > 1]


def listener(c, s):
    """The number of the program behind this socket. A boxed one may know itself by another number
    than the laptop does, so there the system is asked."""
    if s.parent == RUN:
        return int(s.stem.split("-")[1])
    return struct.unpack("3i", c.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]


def chrome_tabs():
    tabs = []
    for s in boxed.sockets(RUN):
        try:
            with socket.socket(socket.AF_UNIX) as c:
                c.settimeout(3)
                c.connect(str(s))
                c.sendall(b'"tabs"')
                data = b""
                while part := c.recv(65536):
                    data += part
                pid = listener(c, s)
            up = parents(pid) or ([] if s.parent == RUN else [pid])
            tabs += [
                dict(
                    t, sock=str(s), browser=up, **({"fox": True} if s.stem.endswith("-fox") else {})
                )
                for t in json.loads(data or b"[]")
            ]
        except ConnectionRefusedError:
            s.unlink(missing_ok=True)
        except (OSError, ValueError):
            pass
    return tabs


def _bus(dest, method, *args):
    if "mpris" in dest and "Properties" not in method and "unittest" in sys.argv[0]:
        return ""  # a test must never stop what somebody is listening to
    return subprocess.run(
        [
            "gdbus",
            "call",
            "--session",
            "--timeout",
            "2",
            "--dest",
            dest,
            "--object-path",
            "/org/mpris/MediaPlayer2" if "mpris" in dest else "/",
            "--method",
            method,
            *args,
        ],
        capture_output=True,
        text=True,
    ).stdout


def players():
    out = []
    # KDE Connect lists the phone's own videos here too; they are not this laptop's
    for d in set(
        re.findall(
            r"org\.mpris\.MediaPlayer2\.(?!kdeconnect)[\w.-]+",
            _bus("org.freedesktop.DBus", "org.freedesktop.DBus.ListNames"),
        )
    ):
        get = lambda k: _bus(
            d, "org.freedesktop.DBus.Properties.Get", "org.mpris.MediaPlayer2.Player", k
        )
        meta = get("Metadata")
        f = lambda k: (re.search(rf"'{k}': <'([^']*)'>", meta) or [None, ""])[1]
        at = re.search(r"(\d+)[^\d]*$", get("Position"))
        title = (re.search(r"'xesam:title': <(['\"])(.*?)\1>", meta) or [None, None, ""])[2]
        out.append(
            {
                "dest": d,
                "name": d.split(".")[3].lower(),
                "at": int(at[1]) / 1e6 if at else 0,
                "long": int(long[1]) / 1e6
                if (long := re.search(r"'mpris:length': <(?:u?int64 )?(\d+)>", meta))
                else 0,
                "url": "" if "chrom" in d else f("xesam:url"),
                "title": title,
                "playing": "Playing" in get("PlaybackStatus"),
            }
        )
    return out


def pause_music():
    # KDE Connect lists the phone's own videos here too; they are not this laptop's
    for d in set(
        re.findall(
            r"org\.mpris\.MediaPlayer2\.(?!kdeconnect)[\w.-]+",
            _bus("org.freedesktop.DBus", "org.freedesktop.DBus.ListNames"),
        )
    ):
        _bus(d, "org.mpris.MediaPlayer2.Player.Pause")
