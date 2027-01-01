#!/usr/bin/python3
"""Athena's one window: how the phone and this laptop are, and everything else a click away. Each
part is a page in it with a way back; the modules fill their own pages, see frame.py.
home.py               opens it, or brings it to the front.
home.py --page NAME   opens one of its pages, in the window that is open already if there is one."""

import argparse, importlib, subprocess, sys, threading, time
from pathlib import Path
from athena import asone, door

HERE = Path(__file__).resolve().parent
ID = "in.grabthrow.Athena"
# what a click opens: its name, its sticker, the module that fills the page, the page it is behind
PAGES = {
    "phone": ("Music & files", "letter.png", "remote", None),
    "notes": ("Notes", "notes.svg", "shelf", None),
    "recent": ("Recent throws", "recent.svg", "recent", None),
    "signs": ("My hand signs", "signs.svg", "mine", None),
    "connect": ("Connect a device", "connect.svg", None, None),
    "android": ("Android phone or computer", "phone.svg", "meet", "connect"),
    "iphone": ("iPhone or iPad", "tablet.svg", "iphone", "connect"),
    "wireless": ("Allow the phone's screen", "screen.svg", "direct", "connect"),
    "check": ("Check & fix", "check.svg", "checkup", None),
}
# what a click does, without a page
DEEDS = {
    "mirror": ("Phone's screen", "screen.svg"),
    "keys": ("Type on the phone", "keys.svg"),
    "find": ("Find my phone", "bell.svg"),
}
GROUPS = (
    ("On the phone", "butter", ("mirror", "keys", "find", "phone")),
    ("Yours", "lilac", ("notes", "recent", "signs")),
    ("Set up", "mint", ("connect", "check")),
)
STALE = 60  # seconds until the phone is asked again when somebody comes back


# how things are


def battery(root=Path("/sys/class/power_supply")):
    """This laptop's own, in the same words as the phone's. Empty without one. A mouse has one too,
    but says that it is only a device's."""
    from athena import remote

    def says(d, k):
        try:
            return (d / k).read_text().strip()
        except OSError:
            return ""

    for d in sorted(root.glob("*")):
        if says(d, "type") == "Battery" and says(d, "scope") != "Device":
            n = says(d, "capacity")
            if n.isdigit():
                return remote.percent(
                    {"percent": int(n), "charging": says(d, "status") == "Charging"}
                )
    return ""


def linked():
    """Whether an Android phone was ever set up here."""
    from athena import own

    return bool((door.note() or {}).get("phone") or door.LINE.exists() or own.PHONE)


def pages():
    """The names of the iPhones and iPads that have a page here."""
    from athena import iphone

    return [d.get("name") or "iPhone" for d in iphone.devices().values()]


def state():
    """What is there, without asking the phone."""
    from athena import direct, own

    s, a = door.tell("card.sock", 2, do="awake")
    if s:
        s.close()
    return {
        "linked": linked(),
        "pages": pages(),
        "name": own.fresh("phone_name") or "Your phone",
        "helper": bool(s),
        "screen": direct.KNOWN.exists(),
        "battery": battery(),
    }


def missing(now, answer=None):
    """The next thing to do, one at a time: (words, what its button says, what the button opens).
    None when nothing is left. answer: what the phone said, None while it is being asked."""
    if not now["linked"] and not now["pages"]:
        return "No phone yet", "Connect", "connect"
    if not now["helper"]:
        return "Throwing isn't ready", "Check", "check"
    if not now["linked"]:
        return None  # the rest is only for Android
    if answer and answer.get("wrong"):
        return f"{now['name']} doesn't answer", "Ask again", "ask"
    if not now["screen"]:
        return "Its screen can come here too", "Allow", "wireless"
    return None


# the window

STYLE = """
.athena { background: #FFF6F1; color: #3B1F33; font-family: "Patrick Hand", "Noto Sans"; }
.athena .card { color: #3B1F33; border: 2.5px solid #3B1F33; border-radius: 22px 18px 24px 17px; padding: 8px 12px 10px 12px; box-shadow: 3px 4px 0 rgba(59,31,51,.16); }
.athena .pink { background: #FFC4D1; } .athena .butter { background: #FFE9AE; } .athena .lilac { background: #E4D8FC; } .athena .mint { background: #CDEBD8; } .athena .white { background: #FFFFFF; }
.athena .head { font-size: 14pt; } .athena .name { font-size: 15pt; } .athena .full { font-size: 12pt; }
.athena .strip { padding: 5px 8px 5px 16px; border-radius: 17px 20px 15px 22px; }
.athena .strip label { font-size: 13pt; }
.athena button.tile { background: none; box-shadow: none; border: none; border-radius: 16px; padding: 4px 2px; font-weight: normal; font-size: 12.5pt; color: #3B1F33; transition: none; }
.athena button.tile:hover { background: rgba(255,255,255,.6); } .athena button.tile:active { background: rgba(255,255,255,.95); }
.athena button.tile:focus-visible, .athena button.go:focus-visible { outline: 3px solid #7B5BD6; outline-offset: 1px; }
.athena button.go { background: #FF9DB5; background-image: none; color: #3B1F33; font-size: 13pt; font-weight: normal; border: 2px solid #3B1F33; border-radius: 15px 12px 16px 11px; padding: 1px 14px; box-shadow: none; }
.athena button.go:hover { background: #FFB3C6; }
.athena button.choice { background: #FFFFFF; background-image: none; color: #3B1F33; border: 2.5px solid #3B1F33; border-radius: 22px 18px 24px 17px; padding: 10px 18px; box-shadow: 3px 4px 0 rgba(59,31,51,.16); font-weight: normal; font-size: 16pt; }
.athena button.choice:hover { background: #FFF0D0; }
.athena button.choice:focus-visible { outline: 3px solid #7B5BD6; outline-offset: 2px; }
.athena .tick { font-size: 19pt; color: #A82A1D; }
.athena.dark { background: #2A2028; color: #FBEDE8; }
.athena.dark .card, .athena.dark button.choice { box-shadow: 3px 4px 0 rgba(0,0,0,.35); }
"""


def sticker(name, size):
    from gi.repository import Gtk

    p = Gtk.Image.new_from_file(str(HERE / "docs/stickers" / name))
    p.set_pixel_size(size)
    p.set_accessible_role(Gtk.AccessibleRole.PRESENTATION)
    return p


def thread():
    """The line between the two: whole while the phone answers, in pieces when it doesn't."""
    from gi.repository import Gtk

    area = Gtk.DrawingArea(hexpand=True, height_request=34, valign=Gtk.Align.CENTER)
    area.whole = False

    def draw(_a, c, w, h):
        c.set_source_rgb(0.23, 0.12, 0.2)
        c.set_line_width(3)
        c.set_line_cap(1)
        if not area.whole:
            c.set_dash([1, 9])
        c.move_to(6, h * 0.6)
        c.curve_to(w * 0.3, h * 1.1, w * 0.62, -h * 0.25, w - 6, h * 0.45)
        c.stroke()

    area.set_draw_func(draw)
    return area


def label(text, kind, **more):
    from gi.repository import Gtk

    return Gtk.Label(label=text, css_classes=[kind], **more)


def button(text, do, kind="go"):
    from gi.repository import Gtk

    b = Gtk.Button(label=text, css_classes=[kind], valign=Gtk.Align.CENTER)
    b.connect("clicked", lambda _: do())
    return b


def later(ask, then):
    from gi.repository import GLib

    def run():
        a = ask()
        GLib.idle_add(lambda: then(a) and False)

    threading.Thread(target=run, daemon=True).start()


def front(Page, open_):
    """The first page."""
    from gi.repository import Adw, Gtk, Pango
    from athena import remote

    page = Page("Athena", STYLE, ["athena"])
    page.asked, page.now, page.answer = -STALE, None, None

    def side(picture):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        name = label("", "name", ellipsize=Pango.EllipsizeMode.END, max_width_chars=13)
        full = label("", "full")
        face = sticker(picture, 66)
        for x in (face, name, full):
            box.append(x)
        return box, name, full, face

    here, here_name, here_full, laptop = side("laptop.png")
    there, there_name, there_full, phone = side("phone.svg")
    here_name.set_label("This laptop")
    line = thread()
    both = Gtk.Box(css_classes=["card", "pink"], spacing=6)
    for x in (here, line, there):
        both.append(x)
    say = label("", "say", xalign=0, hexpand=True, wrap=True)
    does = [None]
    go = button("", lambda: does[0] and does[0]())
    strip = Gtk.Box(css_classes=["card", "white", "strip"], spacing=10, visible=False)
    strip.append(say)
    strip.append(go)

    def tile(name):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text, picture = (PAGES.get(name) or DEEDS[name])[:2]
        box.append(sticker(picture, 50))
        box.append(
            Gtk.Label(label=text, wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=10)
        )
        b = Gtk.Button(child=box, css_classes=["tile"], hexpand=True)
        b.connect("clicked", lambda _: open_(name))
        return b

    left, right = (
        Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, valign=Gtk.Align.CENTER)
        for _ in range(2)
    )
    right.set_hexpand(True)
    left.append(both)
    left.append(strip)
    for title, color, names in GROUPS:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, css_classes=["card", color])
        card.append(label(title, "head", xalign=0, margin_start=4))
        row = Gtk.Box(homogeneous=True, spacing=4)
        for n in names:
            row.append(tile(n))
        card.append(row)
        right.append(card)
    whole = Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL,
        spacing=10,
        margin_start=18,
        margin_end=20,
        margin_top=4,
        margin_bottom=14,
    )
    whole.append(left)
    whole.append(right)
    view = Adw.ToolbarView(
        content=Gtk.ScrolledWindow(child=whole, hscrollbar_policy=Gtk.PolicyType.NEVER)
    )
    view.add_top_bar(Adw.HeaderBar())
    page.set_child(view)

    def show():
        now, a = page.now, page.answer
        if not now:
            return
        other = now["pages"][0] if now["pages"] and not now["linked"] else ""
        here_full.set_label(now["battery"])
        there_name.set_label(now["name"] if now["linked"] else other or "No phone")
        full = remote.percent(a) if a and not a.get("wrong") else ""
        there_full.set_label(
            full or ("" if not now["linked"] else "…" if a is None else "Not reached")
        )
        line.whole = bool(a and not a.get("wrong")) or bool(other)
        line.queue_draw()
        next_ = missing(now, a)
        strip.set_visible(bool(next_))
        if next_:
            say.set_label(next_[0])
            go.set_label(next_[1])
            does[0] = ask if next_[2] == "ask" else lambda: open_(next_[2])

    def known(now):
        """The phone is asked only when there is one: it may take a while to answer."""
        page.now = now
        show()
        if now["linked"]:
            later(lambda: remote.behind("battery"), heard)

    def heard(a):
        page.answer = a
        show()

    def ask(*_):
        page.asked, page.answer = time.monotonic(), None
        later(state, known)

    def back(*_):
        """Something may have been set up since."""
        later(state, lambda now: (setattr(page, "now", now), show()))
        if time.monotonic() - page.asked > STALE:
            ask()

    page.connect("seen", back)
    page.connect("showing", back)
    page.whole, page.left, page.faces = whole, left, (laptop, phone)
    return page


def window(Page, open_):
    """Connect a device: which one?"""
    from gi.repository import Gtk
    from athena import direct

    page = Page("Connect a device", STYLE, ["athena"])
    box = Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL,
        spacing=16,
        valign=Gtk.Align.CENTER,
        halign=Gtk.Align.CENTER,
        margin_start=24,
        margin_end=26,
        margin_bottom=40,
    )
    box.append(label("Which one?", "title-1", margin_bottom=4))
    ticks = {}
    for name in ("android", "iphone", "wireless"):
        text, picture = PAGES[name][:2]
        row = Gtk.Box(spacing=16)
        row.append(sticker(picture, 72))
        row.append(Gtk.Label(label=text, xalign=0, hexpand=True, wrap=True, max_width_chars=24))
        ticks[name] = label("✓", "tick", tooltip_text="Done")
        row.append(ticks[name])
        b = Gtk.Button(child=row, css_classes=["choice"], width_request=360)
        b.connect("clicked", lambda _, n=name: open_(n))
        box.append(b)
    page.fill(box)

    def done(*_):
        for name, good in (
            ("android", linked()),
            ("iphone", bool(pages())),
            ("wireless", direct.KNOWN.exists()),
        ):
            ticks[name].set_opacity(1 if good else 0)

    page.connect("showing", done)
    page.present()


def app():
    from gi.repository import Adw, Gio, GLib
    from athena import frame

    class Window(Adw.ApplicationWindow):
        def __init__(self, app):
            super().__init__(
                application=app,
                title="Athena",
                default_width=900,
                default_height=640,
                width_request=400,
                height_request=400,
            )
            self.nav = frame.Page.pages = Adw.NavigationView()
            self.nav.connect("popped", lambda _, p: p.end())
            self.toasts = Adw.ToastOverlay(child=self.nav)
            self.set_content(self.toasts)
            self.front = front(frame.Page, self.open)
            self.nav.add(self.front)
            # beside each other when there is room, in the size of the system's letters
            wide = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("min-width: 760sp"))
            from gi.repository import Gtk

            wide.add_setter(self.front.whole, "orientation", Gtk.Orientation.HORIZONTAL)
            wide.add_setter(self.front.whole, "spacing", 22)
            wide.add_setter(self.front.left, "width-request", 330)
            for face in self.front.faces:
                wide.add_setter(face, "pixel-size", 120)
            self.add_breakpoint(wide)
            self.connect("close-request", self.shut)
            self.connect("notify::is-active", self.seen)

        def stack(self):
            """The pages that lie on the first one."""
            s = self.nav.get_navigation_stack()
            return [s.get_item(i) for i in range(1, s.get_n_items())]

        def shut(self, _):
            """Each open page ends what it began, as when somebody leaves it."""
            for p in reversed(self.stack()):
                p.end()
            return False

        def seen(self, *_):
            if self.is_active():
                self.nav.get_visible_page().emit("seen")

        def says(self, text):
            self.toasts.add_toast(Adw.Toast(title=text))

        def open(self, name):
            """A click, or --page."""
            if name in DEEDS:
                return self.do(name)
            there, behind = self.nav.get_visible_page().called, PAGES[name][3]
            if there == name:
                return  # it goes on with what it is doing
            if there != behind:
                self.nav.pop_to_page(self.front)
                if behind:
                    self.fill(behind)
            self.fill(name)

        def fill(self, name):
            Page = type("Page", (frame.Page,), {"called": name})
            try:
                if name == "connect":
                    return window(Page, self.open)
                part = importlib.import_module(PAGES[name][2])
                part.window(Page, *([self.notebook] if name == "notes" else []))
            except Exception as e:
                print("not opened", name, repr(e), file=sys.stderr, flush=True)
                self.says(f"{PAGES[name][0]} can't be opened: {e}")

        def notebook(self, folder):
            """An open book is a window of its own."""
            self.start("/usr/bin/python3", HERE / "booklet.py", folder)

        def do(self, name):
            from athena import direct

            if name == "mirror" and not direct.KNOWN.exists():
                return self.open("wireless")
            if name == "find" and not linked():
                return self.open("connect")
            if name == "find":
                self.says("Calling your phone…")
            # asone.py says itself what the phone answered
            self.start(*order(name), tells=name == "find")

        def start(self, *cmd, tells=False):
            def run():
                try:
                    return subprocess.run(
                        [str(c) for c in cmd],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        start_new_session=True,
                    ).returncode
                except OSError:
                    return 1

            wrong = lambda bad: (
                bad and not tells and self.says("That didn't work. Try Check & fix.")
            )
            later(run, wrong)

    class App(Adw.Application):
        def __init__(self):
            super().__init__(application_id=ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)

        def window(self):
            return self.get_active_window() or Window(self)

        def do_command_line(self, line):
            """Also for a second start, which only hands its words over."""
            w = self.window()
            if name := asked(line.get_arguments()[1:]):
                w.open(name)
            w.present()
            return 0

    GLib.set_prgname(ID)  # X11 finds the icon by this
    return App()


def order(name):
    """What starts a deed: the same programs as the shortcuts."""
    return {
        "mirror": ("/usr/bin/python3", HERE / "mirror.py"),
        "keys": ("/usr/bin/python3", HERE / "desks/ask.py", "press", "keys"),
        "find": (HERE / ".venv/bin/python", HERE / "asone.py", "find"),
    }[name]


def asked(args):
    p = argparse.ArgumentParser(prog="home.py", description="Athena's window.")
    p.add_argument("--page", choices=[*PAGES, *DEEDS], help="what to open in it")
    return p.parse_args(args).page


def main(args):
    asked(args)  # a wrong name ends here, not in the window that is open
    return app().run(["athena", *args])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
