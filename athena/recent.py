#!/usr/bin/python3
"""The last throws, for looking one up again: what it was, which way it went and when. Opened from
the app menu.
The list stays on this laptop, in one file only you can read. What is private is never in it: see
quiet()."""

import fcntl, json, os, re, subprocess, sys, tempfile, time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote, urlsplit
from athena import own, pick

FILE = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "athena/recent.json"
ON = "unittest" not in sys.argv[0]  # tests throw nothing
MOST, PART = 500, 20  # kept, and shown at a time

# ---- what may be kept

# Pages and mails about signing in, and those with a code in them
CODE = re.compile(
    r"passwor[dt]|passcode|passkey|one[- ]?time|\botp\b|\b(verif\w*|security|login|log-?in|sign-?in|access|confirmation|backup|recovery) codes?\b|\bcode\b.{0,30}\b\d{4,8}\b|\b\d{4,8}\b.{0,30}\bcode\b|\b2fa\b|two[- ]factor|authenticat|\b(log|sign)[ -]?in\b|recovery (key|phrase)|seed phrase|private key",
    re.I,
)
SECRET = re.compile(
    r"[?&#/](\w*token|code|otp|pass\w*|pwd|\w*key|secret|auth\w*|sess\w*|sid|sig|signature|ticket|jwt)=|/(log-?in|sign-?in|oauth2?|sso|auth|2fa|otp|verify|reset|password\w*)([/?#.]|$)|://(login|signin|accounts?|auth|sso|id)\.|://[^/]*@",
    re.I,
)
MONEY = re.compile(r"bank|\bpay\b|wallet|\bupi\b|authenticat|passw|vault|\botp\b", re.I)
# Chats that aren't in apps.json, by their address and by the name of their program
TALK = re.compile(
    r"://((web\.)?(whatsapp|telegram|skype|snapchat)\.\w+|messages\.google\.com|(www\.)?messenger\.com|(www\.)?instagram\.com/direct|(\w+\.)?discord\.com/channels|app\.slack\.com|teams\.(live|microsoft|cloud\.microsoft)\b|(www\.)?(x|twitter)\.com/messages|(www\.)?linkedin\.com/messaging|(www\.)?facebook\.com/messages|chat\.google\.com|mail\.google\.com/chat|\w+\.signal\.org)",
    re.I,
)
TALKS = re.compile(
    r"signal|thoughtcrime|whatsapp|telegram|discord|slack|teams|messeng|messaging|skype|element|fractal|snapchat|viber|wechat|wire\b|threema|session|\bsms\b",
    re.I,
)


def site_in(url, rules):
    u = urlsplit(url)
    host = (u.hostname or "").lower()
    return any(
        (host == h or host.endswith("." + h))
        and (not path or (u.path + "/").startswith("/" + path + "/"))
        for h, _, path in (r.partition("/") for r in rules)
    )


def quiet(url="", words=(), app="", chat=False):
    """ "no": nothing is kept of it. "app": only which app it was, because it is a chat. "": it may
    be in the list."""
    url = url or ""
    known = next((a for a in pick.KNOWN if app and app in a["android"]), {})
    if known.get("private") or any(
        a.get("private") and site_in(url, a.get("sites", ())) for a in pick.KNOWN
    ):
        return "no"
    if any(CODE.search(w or "") for w in words) or SECRET.search(url) or CODE.search(unquote(url)):
        return "no"
    if (
        MONEY.search(urlsplit(url).hostname or "")
        or app
        and not known
        and any(
            MONEY.search(re.sub(r"[._-]", " ", w or "")) or "bank" in (w or "").lower()
            for w in (app, *words[:1])
        )
    ):
        return "no"
    if (
        chat
        or TALK.search(url)
        or not url
        and (known.get("chat") or TALKS.search(app + " " + known.get("name", "")))
    ):
        return "app"
    return ""


def word(text):
    """Whether copied text may be a password or a code: one word that isn't an ordinary one."""
    t = text.strip()
    return (
        bool(CODE.search(t))
        or " " not in t
        and "\n" not in t
        and (bool(re.search(r"\d", t)) or not t.isalpha() or not (t.islower() or t.istitle()))
    )


# what comes from the window in front; a song may play somewhere else
HERS = (
    "app",
    "text",
    "screenshot",
    "page in app",
    "open file",
)


def leaving(item, ctx):
    """The same for something that leaves this laptop. When in doubt, no."""
    try:
        return _leaving(item, ctx)
    except Exception as e:
        print("not in the list", type(e).__name__, flush=True)
        return "no"


def _leaving(item, ctx):
    kind, cls = item["kind"], (ctx.get("wm_class") or "").lower() if item["kind"] in HERS else ""
    if (
        item.get("secret")
        or item["send"] == "none"
        or kind.startswith("private")
        or cls
        and re.search(pick.SECRETS, cls)
    ):
        return "no"
    if item["send"] == "text":
        return "no" if word(item["value"]) else ""
    if item["send"] == "tabs":
        every = {quiet(t["url"], (t.get("title"),)) for t in item["tabs"]}
        return "no" if "no" in every else "app" if "app" in every else ""
    name = (
        next(iter((pick.phone_app(cls) or {}).get("android", ())), "")
        if cls and not pick.is_browser(cls)
        else ""
    )
    files = (
        [os.path.basename(f) for f in item["value"]]
        if item["send"] == "files" and kind != "screenshot"
        else []
    )
    return quiet(
        item["value"] if item["send"] == "link" else "",
        (item.get("name"), item.get("title"), item.get("label"), *files),
        name or ("" if pick.is_browser(cls) else cls),
        bool(item.get("chat")),
    )


# ---- the list


@contextmanager
def kept(write=False):
    """Reads the file, and writes it back. Throws and the window can both be at it."""
    FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(os.open(FILE.with_suffix(".lock"), os.O_RDWR | os.O_CREAT, 0o600), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        try:
            d = json.loads(FILE.read_text())
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        d.setdefault("keep", True)
        d.setdefault("names", False)
        d["items"] = [
            i
            for i in d.get("items") or ()
            if isinstance(i, dict) and isinstance(i.get("at"), (int, float))
        ]
        yield d
        if write:
            n, new = tempfile.mkstemp(prefix=".recent-", dir=FILE.parent)  # made for you only
            try:
                with os.fdopen(n, "w") as f:
                    json.dump(d, f, ensure_ascii=False)
                os.replace(new, FILE)
            except BaseException:
                Path(new).unlink(missing_ok=True)
                raise


def day(at):
    return time.strftime("%Y-%m-%d", time.localtime(at))


def same(a, b):
    return all(
        a.get(k) == b.get(k) for k in ("way", "kind", "title", "open", "chat", "mate")
    ) and day(a["at"]) == day(b["at"])


def add(one):
    """The same thing again on the same day is one line, with the latest time."""
    with kept(True) as d:
        if not d["keep"]:
            return
        if not d["names"]:
            one = {k: v for k, v in one.items() if k != "chat"}
        old = next((i for i in d["items"] if same(i, one)), None)
        if old:
            d["items"].remove(old)
            one = dict(one, n=old.get("n", 1) + 1)
        d["items"] = sorted([one, *d["items"]], key=lambda i: -i["at"])[:MOST]


def safely(f):
    def run(*a):
        if ON:
            try:
                f(*a)
            except Exception as e:
                # never the reason why a throw fails
                print("not in the list", type(e).__name__, flush=True)

    return run


def one(way, kind, title, open_="", **more):
    return {
        "way": way,
        "kind": kind,
        "title": re.sub(r"\s+", " ", str(title or "")).strip()[:120],
        "open": open_,
        "at": round(time.time(), 3),
        "n": 1,
        **{k: v for k, v in more.items() if v},
    }


def app_of(url):
    return next((a["name"] for a in pick.KNOWN if site_in(url, a.get("sites", ()))), "")


def chat_name(c):
    return str(c.get("name") or "")[:80] if isinstance(c, dict) else ""


def made(item, ctx):
    """How it reads in the list, or None when nothing may be kept of it. mate: the other computer it
    went to."""
    i = _made(item, ctx)
    m = i and item.get("to") and mate(item["to"])
    return dict(i, mate=m) if m else i


def mate(id):
    from athena import mates

    return (mates.get(id) or {}).get("name") or "Another computer"


def _made(item, ctx):
    if item["kind"] == "call":
        # its address holds the key of that one call
        return one("sent", "call", item.get("label") or "Call")
    how = leaving(item, ctx)
    kind, send, v = item["kind"], item["send"], item["value"]
    if how == "no":
        return
    if send == "tabs":
        return one("sent", "tabs", item["title"], "" if how else " ".join(v))
    if how == "app":
        name = (
            send == "link"
            and app_of(v)
            or item.get("name")
            or (pick.phone_app((ctx.get("wm_class") or "").lower()) or {}).get("name")
            or ctx.get("app")
            or "Chat"
        )
        address = next((a.get("chat") for a in pick.KNOWN if a["name"] == name), "")
        return one("sent", "chat", name, address, chat=chat_name(item.get("chat")))
    if send == "link":
        if kind == "notebook":
            return one("sent", "notebook", notebook(v, named=True) or "A notebook", v)
        return one(
            "sent",
            "link",
            pick.bare((item.get("tab") or {}).get("title"))
            or item.get("title")
            or item.get("label")
            or urlsplit(v).hostname,
            v,
        )
    if send == "text":
        return one("sent", "text", "Copied text")
    if send == "app":
        return one("sent", "app", item.get("name") or item.get("label"))
    f = os.path.abspath(v[0])
    # made for the throw, gone soon
    mine = f.startswith((str(pick.RUN), str(pick.ZIPS), "/tmp/", str(Path.home() / ".cache")))
    picture = kind in ("screenshot", "copied picture")
    return one(
        "sent",
        "picture" if picture else "file",
        "A picture"
        if picture
        else item.get("label")
        if mine and item.get("label")
        else os.path.basename(f) + (f" +{len(v) - 1}" if len(v) > 1 else ""),
        "" if mine else f,
    )


@safely
def sent(item, ctx):
    line = made(item, ctx)
    line and add(line)


@safely
def received(w, found, picture=False):
    add_ = lambda i: add(dict(i, mate=w["from"]) if w.get("from") else i)
    kind, what = found or ("", "")
    app, label = w.get("app") or "", w.get("label") or ""
    address = what if kind in ("page", "site", "front", "address") else ""
    m = w.get("media") if isinstance(w.get("media"), dict) else {}
    m = m if m.get("app") == app else {}
    name = m.get("title") or w.get("title") or w.get("name") or ""
    how = (
        "no"
        if w.get("private")
        else quiet(
            w.get("url") or (address if kind == "page" else ""),
            (label, name, w.get("file")),
            app,
            bool(w.get("chat")),
        )
    )
    if how == "no":
        return
    if w.get("copied") and kind not in ("page", "file"):  # that something came, never what it said
        text = str(w.get("text") or "")
        return None if not text or word(text) else add_(one("received", "text", "Copied text"))
    if w.get("call"):
        return add_(one("received", "call", label or "Call"))
    if how == "app":
        return add_(
            one(
                "received",
                "chat",
                label or app_of(address) or "Chat",
                address if kind in ("site", "front") else "",
                chat=chat_name(w.get("chat")),
            )
        )
    if kind == "paper":
        return add_(one("received", "text" if what == "text" else "picture", "A page"))
    if kind == "tabs":
        return (
            None
            if any(quiet(u) for u in what.split())
            else add_(one("received", "tabs", w.get("title") or "Tabs", what))
        )
    if kind == "file":
        return add_(one("received", "file", os.path.basename(str(what)), str(what)))
    if kind == "page":
        return add_(one("received", "link", name or urlsplit(address).hostname, address))
    add_(
        one("received", "picture" if picture else "app", label or name or "An app", str(what or ""))
    )


def change(**switches):
    with kept(True) as d:
        d.update(switches)
        if not d["names"]:
            for i in d["items"]:
                i.pop("chat", None)


def clear():
    with kept(True) as d:
        d["items"] = []


def remove(i):
    with kept(True) as d:
        d["items"] = [x for x in d["items"] if not (same(x, i) and x["at"] == i["at"])]


# ---- how it reads


def when(at, now=None):
    t, n = time.localtime(at), time.localtime(now)
    ago = (
        time.mktime((*n[:3], 12, 0, 0, 0, 0, -1)) - time.mktime((*t[:3], 12, 0, 0, 0, 0, -1))
    ) / 86400
    return (
        "Today"
        if round(ago) <= 0
        else "Yesterday"
        if round(ago) == 1
        else time.strftime("%A", t)
        if ago < 6.5
        else f"{t.tm_mday} " + time.strftime("%B" if t.tm_year == n.tm_year else "%B %Y", t)
    )


def line(i):
    if i.get("mate"):
        return (
            f"Waiting for {i['mate']}"
            if i.get("waits")
            else ("To " if i.get("way") == "sent" else "From ")
            + i["mate"]
            + (f" · {i['n']} times" if i.get("n", 1) > 1 else "")
        )
    return (
        own.words("Waiting for {phone}")
        if i.get("waits")
        else ("Laptop to phone" if i.get("way") == "sent" else "Phone to laptop")
        + (f" · {i['n']} times" if i.get("n", 1) > 1 else "")
    )


def title(i):
    return (i.get("title") or "Something") + (f" · {i['chat']}" if i.get("chat") else "")


def order(i):
    """The program and what it opens, or None when there is nothing left to open."""
    o, kind = i.get("open") or "", i.get("kind")
    if o.startswith("athena:notes/"):
        return ["/usr/bin/python3", str(Path(__file__).with_name("booklet.py")), *notebook(o)]
    if kind == "tabs":
        from athena import bring

        return bring.tabs(o.split())
    if kind == "file":
        return ["xdg-open", o] if o and os.path.exists(o) else None
    if re.match(r"https?://|spotify:", o):
        return ["xdg-open", o]
    if kind in ("app", "chat", "call"):
        from athena import bring

        o = o if o.endswith(".desktop") else bring.laptop_app(i.get("title") or "", None)
        return ["gio", "launch", o] if o else None


def notebook(o, named=False):
    """What the viewer needs to open it at its page, or how it is called now."""
    from athena import shelf

    p = o.split("/")
    f = next((f for f in shelf.booklets() if f.name == unquote(p[1])), None)
    return (f and shelf.name(f)[0]) if named else [str(f), p[2]] if f and len(p) > 2 else []


def again(i):
    """To the phone once more. Only what can go without its window. Python: this one may lack what
    the line needs."""
    o = i.get("open") or ""
    how = (
        []
        if i.get("kind") == "tabs"
        else ["--link"]
        if pick.web(o)
        else [""]
        if i.get("kind") == "file" and os.path.isfile(o)
        else []
    )
    return (
        [
            os.environ.get("ATHENA_PYTHON")
            or str(Path(__file__).resolve().with_name(".venv") / "bin/python"),
            str(Path(__file__).resolve().with_name("post.py")),
            *filter(None, how),
            o,
        ]
        if how
        else None
    )


# ---- the window

STYLE = """
.recent { background: #FFF6F1; }
.recent listview { background: transparent; }
.recent listview > row { padding: 0; margin: 0 26px; border-radius: 14px; background: transparent; }
.recent listview > row.activatable:hover { background: rgba(255, 143, 179, .18); }
.recent .day { font-family: "Patrick Hand", "Noto Sans"; font-size: 22px; color: #3B1F33; margin: 20px 10px 4px 10px; }
.recent .what { font-family: "Patrick Hand", "Noto Sans"; font-size: 19px; color: #3B1F33; }
.recent .way, .recent .at { font-size: 13px; color: #7A576C; }
.recent .hello { font-family: "Patrick Hand", "Noto Sans"; font-size: 34px; color: #3B1F33; }
.recent .dot { min-width: 40px; min-height: 40px; border-radius: 20px; color: #3B1F33; font-family: "Patrick Hand", "Noto Sans"; font-size: 21px; }
.recent .pick { font-family: "Patrick Hand", "Noto Sans"; font-size: 18px; color: #3B1F33; background: #FFFFFF; border-radius: 16px; padding: 2px 18px; }
.recent .pick:checked { background: #FF9DB5; }
.recent.dark { background: #2A2028; }
.recent.dark .day, .recent.dark .what, .recent.dark .hello { color: #FBEDE8; }
.recent.dark .way, .recent.dark .at { color: #C6ABBA; }
.recent.dark .pick { background: #3D2937; color: #FBEDE8; }
.recent.dark .pick:checked { background: #FF9DB5; color: #3B1F33; }
.dot0 { background: #FFC4D1; } .dot1 { background: #FFE08A; } .dot2 { background: #DCCDFB; } .dot3 { background: #BFE6CF; } .dot4 { background: #BBD6FF; }
"""
ICONS = {
    "file": "text-x-generic-symbolic",
    "picture": "image-x-generic-symbolic",
    "text": "edit-paste-symbolic",
    "tabs": "view-paged-symbolic",
    "call": "call-start-symbolic",
    "notebook": "accessories-dictionary-symbolic",
}


def main():
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk

    class Row(GObject.Object):
        def __init__(self, day="", one=None):
            super().__init__()
            self.day, self.one = day, one

    class Recent(Adw.ApplicationWindow):
        def __init__(self, app):
            super().__init__(
                application=app, title="Recent throws", default_width=620, default_height=740
            )
            css = Gtk.CssProvider()
            css.load_from_data(STYLE, -1)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 600)
            acts = Gio.SimpleActionGroup()
            self.insert_action_group("recent", acts)
            menu = Gio.Menu()
            self.acts = {}
            for k, t in (("keep", "Keep this list"), ("names", "Show chat names")):
                a = self.acts[k] = Gio.SimpleAction.new_stateful(k, None, GLib.Variant("b", False))
                a.connect("activate", self.switch)
                acts.add_action(a)
                menu.append(t, "recent." + k)
            a = self.acts["clear"] = Gio.SimpleAction.new("clear", None)
            a.connect("activate", lambda *_: self.ask("Clear the whole list?", "Clear all", clear))
            acts.add_action(a)
            menu.append("Clear all…", "recent.clear")
            bar = Adw.HeaderBar()
            bar.pack_end(
                Gtk.MenuButton(
                    icon_name="open-menu-symbolic", menu_model=menu, tooltip_text="This list"
                )
            )
            self.want, first = "all", None
            picks = Gtk.Box(spacing=8, margin_start=36, margin_top=14, margin_bottom=4)
            for k, t in (("all", "All"), ("sent", "Sent"), ("received", "Received")):
                b = Gtk.ToggleButton(label=t, css_classes=["pick"], group=first, active=k == "all")
                first = first or b
                picks.append(b)
                b.connect("toggled", lambda b, k=k: b.get_active() and self.only(k))
            self.store = Gio.ListStore(item_type=Row)
            make = Gtk.SignalListItemFactory()
            make.connect("setup", self.setup)
            make.connect("bind", self.bind)
            self.list = Gtk.ListView(
                model=Gtk.NoSelection(model=self.store),
                factory=make,
                single_click_activate=True,
                vexpand=True,
            )
            self.list.connect("activate", lambda _, n: self.open(self.store.get_item(n).one))
            scroll = Gtk.ScrolledWindow(
                child=self.list, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER
            )
            self.at = scroll.get_vadjustment()
            for s in ("value-changed", "changed"):
                self.at.connect(s, lambda *_: self.near() and self.soon())
            self.none = Gtk.Label(
                css_classes=["hello"],
                vexpand=True,
                valign=Gtk.Align.CENTER,
                wrap=True,
                justify=Gtk.Justification.CENTER,
            )
            self.stack = Gtk.Stack()
            self.stack.add_named(scroll, "list")
            self.stack.add_named(self.none, "none")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            box.append(picks)
            box.append(self.stack)
            self.toasts = Adw.ToastOverlay(child=box)
            self.view = Adw.ToolbarView(content=self.toasts, css_classes=["recent"])
            self.view.add_top_bar(bar)
            self.set_content(self.view)
            look = Adw.StyleManager.get_default()
            shade = lambda *_: (
                self.view.add_css_class("dark")
                if look.get_dark()
                else self.view.remove_css_class("dark")
            )
            look.connect("notify::dark", shade)
            shade()
            self.items, self.shown, self.waits, self.later = [], 0, 0, 0
            self.read()
            self.watch = Gio.File.new_for_path(str(FILE.parent)).monitor_directory(
                Gio.FileMonitorFlags.WATCH_MOVES, None
            )
            self.watch.connect("changed", self.changed)

        def changed(self, _, f, other, *more):
            if (
                any(x and x.get_basename() in (FILE.name, "waiting.json") for x in (f, other))
                and not self.later
            ):
                self.later = GLib.timeout_add(300, self.read)

        def read(self):
            self.later = 0
            many = max(PART, self.shown)
            from athena import later

            with kept() as d:
                self.all, self.keep = d["items"], d["keep"]
            self.all = [*later.waiting(), *self.all]
            self.acts["keep"].set_state(GLib.Variant("b", d["keep"]))
            self.acts["names"].set_state(GLib.Variant("b", d["names"]))
            self.acts["clear"].set_enabled(any(not i.get("waits") for i in self.all))
            self.fill(many)
            return False

        def only(self, k):
            self.want = k
            self.fill(PART)
            self.at.set_value(0)

        def fill(self, many):
            place = self.at.get_value()
            self.items = [i for i in self.all if self.want in ("all", i.get("way"))]
            self.shown, self.last = 0, None
            self.store.remove_all()
            self.more(many)
            self.stack.set_visible_child_name("list" if self.items else "none")
            self.none.set_text("This list is off" if not self.keep else "No throws yet")
            GLib.idle_add(lambda: self.at.set_value(place) and False)

        def near(self):
            return (
                self.shown < len(self.items)
                and self.at.get_value() + self.at.get_page_size() * 1.6 > self.at.get_upper()
            )

        def soon(self):
            if not self.waits:
                self.waits = GLib.idle_add(self.next)

        def next(self):
            self.waits = 0
            self.near() and self.more(PART)
            return False

        def more(self, many):
            """The next part of the list."""
            rows = []
            for i in self.items[self.shown : self.shown + many]:
                if (d := when(i["at"])) != self.last:
                    rows.append(Row(day=d))
                    self.last = d
                rows.append(Row(one=i))
            self.shown = min(len(self.items), self.shown + many)
            self.store.splice(self.store.get_n_items(), 0, rows)

        def setup(self, _, cell):
            """One line, used again and again for whatever scrolls into sight."""
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            cell.day = Gtk.Label(xalign=0, css_classes=["day"])
            row = cell.row = Gtk.Box(
                spacing=14, margin_top=7, margin_bottom=7, margin_start=10, margin_end=6
            )
            cell.dot = Gtk.Stack(
                hhomogeneous=True, valign=Gtk.Align.CENTER, overflow=Gtk.Overflow.HIDDEN
            )
            cell.letter, cell.icon = Gtk.Label(), Gtk.Image(pixel_size=20)
            cell.dot.add_child(cell.letter)
            cell.dot.add_child(cell.icon)
            says = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER
            )
            cell.what = Gtk.Label(xalign=0, ellipsize=3, css_classes=["what"])
            cell.way = Gtk.Label(xalign=0, css_classes=["way"])
            says.append(cell.what)
            says.append(cell.way)
            cell.at = Gtk.Label(css_classes=["at"])
            dots = Gtk.Button(
                icon_name="view-more-symbolic",
                css_classes=["flat", "circular"],
                valign=Gtk.Align.CENTER,
                tooltip_text="More",
            )
            dots.connect("clicked", lambda b: self.menu(b, cell.get_item().one))
            right = Gtk.GestureClick(button=3)
            right.connect("pressed", lambda *_: self.menu(dots, cell.get_item().one))
            row.add_controller(right)
            for w in (cell.dot, says, cell.at, dots):
                row.append(w)
            box.append(cell.day)
            box.append(row)
            cell.set_child(box)

        def bind(self, _, cell):
            r = cell.get_item()
            i = r.one
            cell.day.set_visible(not i)
            cell.row.set_visible(bool(i))
            cell.set_activatable(bool(i))
            cell.set_focusable(bool(i))
            if not i:
                cell.day.set_text(r.day)
                return
            icon, name = ICONS.get(i.get("kind")), title(i)
            cell.what.set_text(name)
            cell.way.set_text(line(i))
            cell.at.set_text(time.strftime("%H:%M", time.localtime(i["at"])))
            cell.icon.set_from_icon_name(icon)
            cell.letter.set_text(next((c for c in name if c.isalnum()), "•").upper())
            cell.dot.set_visible_child(cell.icon if icon else cell.letter)
            cell.dot.set_css_classes(["dot", f"dot{sum(map(ord, name)) % 5}"])
            cell.set_accessible_label(f"{name}, {line(i)}, {cell.at.get_text()}")

        def menu(self, at, i):
            pop, box = Gtk.Popover(), Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            share = again(i)
            rows = (
                (
                    ("Open", order(i) and (lambda: self.open(i))),
                    ("Take back", lambda: self.take_back(i)),
                )
                if i.get("waits")
                else (
                    ("Open", lambda: self.open(i)),
                    ("Throw to phone", share and (lambda: self.throw(i, share))),
                    ("Remove", lambda: self.remove(i)),
                )
            )
            for t, do in rows:
                if do:
                    b = Gtk.Button(label=t, css_classes=["flat"])
                    b.connect("clicked", lambda _, do=do: (pop.popdown(), do()))
                    box.append(b)
            pop.set_child(box)
            pop.set_parent(at)
            pop.connect("closed", lambda p: GLib.idle_add(lambda: p.unparent() and False))
            pop.popup()

        def remove(self, i):
            remove(i)
            self.read()

        def take_back(self, i):
            from athena import later

            self.toasts.add_toast(
                Adw.Toast(
                    title="Taken back"
                    if later.drop(i["waits"], always=False)
                    else own.words("It is on {phone} already")
                )
            )
            self.read()

        def open(self, i):
            if not i:
                return
            o = order(i)
            if o:
                subprocess.Popen(
                    o,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            else:
                self.toasts.add_toast(
                    Adw.Toast(
                        title="It isn't here any more"
                        if i.get("kind") == "file"
                        else "There is nothing to open"
                    )
                )

        def throw(self, i, share):
            def done(p, r):
                good = p.wait_finish(r) and p.get_successful()
                self.toasts.add_toast(
                    Adw.Toast(
                        title=own.words("It is on {phone}" if good else "{phone} didn't take it")
                    )
                )
                if good:
                    add(dict(i, way="sent", at=round(time.time(), 3), n=1))

            Gio.Subprocess.new(
                share, Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE
            ).wait_async(None, done)

        def ask(self, what, yes, do, no="Cancel"):
            d = Adw.MessageDialog(transient_for=self, heading=what)
            d.add_response("no", no)
            d.add_response("yes", yes)
            d.set_response_appearance("yes", Adw.ResponseAppearance.DESTRUCTIVE)
            d.connect("response", lambda _, r: r == "yes" and (do(), self.read()))
            d.present()

        def switch(self, a, _):
            on = not a.get_state().get_boolean()
            change(**{a.get_name(): on})
            self.read()
            if a.get_name() == "keep" and not on and self.all:
                self.ask("Clear what is already here?", "Clear all", clear, "Leave it")

    app = Adw.Application(application_id="in.grabthrow.Recent")
    app.connect("activate", lambda a: (a.get_active_window() or Recent(a)).present())
    return app.run([])


if __name__ == "__main__":
    sys.exit(main())
