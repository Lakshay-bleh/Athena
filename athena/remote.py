#!/usr/bin/python3
"""The phone from here, and this laptop from the phone.

remote.py                     a small window: the phone's battery, its music, ringing it, sending
files, and the commands it may start here.
remote.py battery             how full the phone is.
remote.py media play|next|previous    a press of the phone's own button. Nothing here presses one by
itself.

From the phone come presses for the players here, its finger as a mouse and its keys
(shell-ext/start.js moves the pointer), and the number of a command you wrote down yourself.
A command is never sent as words: the phone only hears its name."""

import hashlib, json, os, subprocess, sys, threading, time
from pathlib import Path
from athena import asone, door

PRESS = {"play": "PlayPause", "next": "Next", "previous": "Previous"}
LOUD = {"louder": "+5%", "quieter": "-5%"}


def settings():
    try:
        c = json.loads(asone.config().read_text())
    except (OSError, ValueError):
        return {}
    return c if isinstance(c, dict) else {}


# what the phone may start here


def commands():
    """{number: (name, shell line)}. The number is made of both, so a command that was changed isn't
    started by an old press."""
    all_ = settings().get("commands")
    return (
        {
            hashlib.sha256(json.dumps([n, l]).encode()).hexdigest()[:20]: (n, l)
            for n, l in all_.items()
            if isinstance(l, str) and l.strip() and n.strip()
        }
        if isinstance(all_, dict)
        else {}
    )


def listed(w):
    return {
        "ok": True,
        "off": off() or "",
        "commands": [{"id": k, "name": n[:60]} for k, (n, _) in list(commands().items())[:60]],
    }


def run(w):
    """By its number and nothing else."""
    one = commands().get(w.get("id")) if isinstance(w.get("id"), str) else None
    if not one:
        return {"ok": False, "why": "This command was changed on the laptop. Open the list again."}
    subprocess.Popen(
        ["sh", "-c", one[1]],
        cwd=Path.home(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return {"ok": True}


# the players here


def media(w):
    """Which players there are, and a press for one of them. pick.players leaves out the phone's own
    videos, which other programs list here too."""
    from athena import pick

    do = w.get("do")
    if do in LOUD:
        subprocess.run(
            ["pactl", "set-sink-volume", "@DEFAULT_SINK@", LOUD[do]], capture_output=True, timeout=5
        )
        return {"ok": True}
    all_ = sorted(pick.players(), key=lambda p: not p["playing"])
    if do in PRESS:
        one = (
            next((p for p in all_ if p["dest"] == w["player"]), None)
            if w.get("player")
            else all_[0]
            if all_
            else None
        )
        if not one:
            return {"ok": False, "why": "Nothing plays on the laptop."}
        pick._bus(one["dest"], f"org.mpris.MediaPlayer2.Player.{PRESS[do]}")
        return {"ok": True}
    return {
        "ok": True,
        "players": [
            {
                "id": p["dest"],
                "name": p["name"][:40],
                "title": p["title"][:120],
                "playing": p["playing"],
            }
            for p in all_[:12]
        ],
    }


# the phone as mouse and keyboard

NAMED = (
    "BackSpace",
    "Delete",
    "Return",
    "Left",
    "Right",
    "Up",
    "Down",
    "Home",
    "End",
    "Tab",
    "Page_Up",
    "Page_Down",
    "Escape",
)


def move(m):
    """Only what a finger can do, or None."""

    def two(k, most):
        return (
            [max(-most, min(most, float(x))) for x in m[k]]
            if isinstance(m.get(k), list)
            and len(m[k]) == 2
            and all(isinstance(x, (int, float)) and x == x for x in m[k])
            else None
        )

    for k, most in (("move", 4000), ("scroll", 400)):
        if xy := two(k, most):
            return {k: xy}
    if m.get("button") in ("left", "right", "middle") and m.get("is") in ("tap", "down", "up"):
        return {"button": m["button"], "is": m["is"]}
    if m.get("key") in NAMED:
        return {"key": m["key"]}
    if isinstance(m.get("text"), str) and 0 < len(m["text"]) <= 500:
        return {"text": m["text"]}


OFF = "The touchpad is off. Ask your laptop, then tap “Allow” there. Or open “Athena: Phone” on the laptop and switch it on."
NEVER = "This laptop's desktop doesn't let the phone be its mouse. After an update, log out and back in once."


def allowed():
    return settings().get("phone_mouse") is True


def off():
    """Why the phone may not move the pointer here, or None. Nobody has it unless it was switched
    on, and only a desktop that can do it has the switch."""
    if allowed():
        return None
    line, a = door.tell("card.sock", 2, do="touch", able=True)
    line and line.close()
    return OFF if a.get("ok") else NEVER


ASKED = door.RUN / "pointer-asked"


def wish(w):
    """The phone would like to be the touchpad. Only a tap here allows it; what the phone says never
    does. One question at a time."""
    why = off()
    if why != OFF:
        return {"ok": True, "on": why is None, **({"why": why} if why else {})}
    try:
        old = time.time() - ASKED.stat().st_mtime < 40
    except OSError:
        old = False
    if not old:
        door.RUN.mkdir(mode=0o700, parents=True, exist_ok=True)
        ASKED.touch()
        subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "allow"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    return {"ok": True, "on": False, "asked": True}


def allow():
    """The question on this screen."""
    from athena import own

    try:
        said = subprocess.run(
            [
                "notify-send",
                "-a",
                "Athena",
                "-u",
                "critical",
                "-t",
                "35000",
                "--action=yes=Allow",
                "--action=no=Not now",
                "Athena",
                own.words("Let {phone} be the touchpad and keyboard for this laptop?"),
            ],
            capture_output=True,
            text=True,
            timeout=40,
        ).stdout.strip()
        if said == "yes":
            asone.settle(phone_mouse=True)
        return said == "yes"
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False
    finally:
        ASKED.unlink(missing_ok=True)


def touch(hear, say):
    """Until the phone is done, goes quiet, or this laptop is locked. A sign stays on the screen
    that long."""

    def no(why):
        say({"t": "over", "why": why})

    if why := off():
        return no(why)
    line, a = door.tell("card.sock", 3, do="touch", begin=True)
    if not line or not a.get("ok"):
        if line:
            line.close()
        s, b = door.tell("card.sock", 3, do="awake")
        s and s.close()
        return no("Unlock the laptop first." if s and b.get("ok") is False else NEVER)
    with line, line.makefile("r") as said:
        say({"t": "touch"})
        look = time.monotonic()
        while True:
            m = hear()
            if time.monotonic() - look > 1:
                look = time.monotonic()
                if not allowed():
                    return no(OFF)  # switched off in the middle
            if m.get("do") == "over":
                return
            m = move(m)
            if not m:
                continue
            line.sendall((json.dumps({"do": "touch", **m}) + "\n").encode())
            if not json.loads(said.readline() or "{}").get("ok"):
                return no("The laptop was locked.")


DOES = {"commands": listed, "run": run, "media": media, "pointer": wish}


# the phone from here


def percent(a):
    n = (a or {}).get("percent")
    return (
        None
        if a is None
        else f"{n}%" + (", charging" if a.get("charging") else "")
        if isinstance(n, int) and 0 <= n <= 100
        else ""
    )


def phone(what, do=""):
    """One question or one press. {"wrong": words} when it didn't work."""
    a = asone.ask({"ask": what, **({"do": do} if do else {})}, 6, 5)
    if a is None:
        return {"wrong": "Your phone didn't answer. Open Athena there once, or update it."}
    return {"wrong": str(a["why"])} if a.get("why") else a


def keep(name, line):
    """Writes a command down; without a line it goes."""
    all_ = settings().get("commands")
    all_ = dict(all_) if isinstance(all_, dict) else {}
    all_.pop(name, None)
    if line.strip():
        all_[name.strip()[:60]] = line.strip()
    asone.settle(commands=all_ or None)


STYLE = """
.remote { background: #FFFAF1; font-family: "Patrick Hand", "Noto Sans"; color: #3B1F33; }
.remote headerbar { background: #FFEFEE; box-shadow: none; }
.remote .card { background: #FFFFFF; border: 2.5px solid #3B1F33; border-radius: 22px 18px 24px 17px; padding: 14px 18px; box-shadow: 3px 4px 0 rgba(59,31,51,.16); }
.remote .pink { background: #FFC4D1; } .remote .butter { background: #FFE08A; } .remote .lilac { background: #DCCDFB; }
.remote label.big { font-size: 32px; color: #3B1F33; } .remote label.head { font-size: 23px; color: #3B1F33; } .remote label.plain { font-size: 17px; color: #3B1F33; } .remote headerbar, .remote headerbar label, .remote headerbar button { color: #3B1F33; }
.remote label.wrong { font-size: 17px; color: #A82A1D; }
.remote button.go { background: #FFFFFF; background-image: none; color: #3B1F33; font-size: 19px; font-weight: normal; border: 2.5px solid #3B1F33; border-radius: 17px 14px 18px 13px; padding: 5px 18px; box-shadow: none; }
.remote button.go:hover { background: #FFFAF1; } .remote button.go:active { background: #FFD0DA; } .remote button.go:focus-visible { outline: 3px solid #7B5BD6; outline-offset: 2px; }
.remote button.small { font-size: 16px; padding: 1px 12px; border-width: 2px; }
.remote entry { background: #FFFFFF; color: #3B1F33; font-size: 17px; border: 2px solid #3B1F33; border-radius: 13px; box-shadow: none; }
.remote switch { background: #EADFE6; border: 2px solid #3B1F33; } .remote switch:checked { background: #FF9DB5; } .remote switch slider { background: #FFFFFF; border: 2px solid #3B1F33; }
.remote progressbar trough { min-height: 14px; border: 2px solid #3B1F33; border-radius: 9px; background: #FFFFFF; } .remote progressbar progress { min-height: 14px; border-radius: 7px; background: #FF9DB5; }
"""


def window():
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gio, GLib, Gtk
    from athena import own

    # this one may lack what the line needs
    python = os.environ.get("ATHENA_PYTHON") or str(asone.HERE / ".venv/bin/python")

    def ask(*args):
        try:
            return json.loads(
                subprocess.run(
                    [python, str(asone.HERE / "remote.py"), *args],
                    capture_output=True,
                    text=True,
                    timeout=40,
                )
                .stdout.strip()
                .splitlines()[-1]
            )
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            return {"wrong": 'That didn\'t work. "Athena: Check" tells what is missing.'}

    class Window(Adw.ApplicationWindow):
        def __init__(self, app):
            super().__init__(
                application=app, title="Athena: Phone", default_width=480, default_height=720
            )
            self.page = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL,
                spacing=16,
                margin_top=16,
                margin_bottom=26,
                margin_start=20,
                margin_end=22,
            )
            self.name = own.words("{phone}")[:1].upper() + own.words("{phone}")[1:]
            self.battery, self.wrong, self.song = (
                self.words("", "plain"),
                self.words("", "wrong"),
                self.words("", "plain"),
            )
            self.wrong.set_visible(False)
            self.bar = Gtk.ProgressBar(visible=False)
            self.card(
                "pink",
                self.words(self.name, "big"),
                self.battery,
                self.bar,
                self.wrong,
                self.row(("Ring it", self.ring), ("Send files", self.files)),
                sticker="letter",
            )
            self.switch = Gtk.Switch(active=allowed(), valign=Gtk.Align.CENTER)
            self.switch.update_property(
                [Gtk.AccessibleProperty.LABEL], ["Phone as touchpad and keyboard"]
            )
            head = Gtk.Box(spacing=12)
            t = self.words("Phone as touchpad & keyboard", "head")
            t.set_hexpand(True)
            head.append(t)
            head.append(self.switch)
            self.hint = self.words("", "plain")
            self.switch.connect("notify::active", lambda *_: self.finger())
            self.finger(False)
            self.card("lilac", head, self.hint, sticker="mouse")
            self.card(
                "butter",
                self.words("Playing on the phone", "head"),
                self.song,
                self.row(
                    ("Back", lambda: self.press("previous")),
                    ("Play or pause", lambda: self.press("play")),
                    ("Next", lambda: self.press("next")),
                ),
            )
            self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            self.what, self.line = (
                Gtk.Entry(placeholder_text="Name", width_chars=9),
                Gtk.Entry(placeholder_text="Command", hexpand=True),
            )
            self.line.connect("activate", lambda _: self.add())
            new = self.row(("Add", self.add))
            new.prepend(self.line)
            new.prepend(self.what)
            self.card("", self.words("Commands the phone may start here", "head"), self.list, new)
            view = Adw.ToolbarView(
                content=Gtk.ScrolledWindow(child=self.page, hscrollbar_policy=Gtk.PolicyType.NEVER),
                css_classes=["remote"],
            )
            view.add_top_bar(Adw.HeaderBar())
            self.set_content(view)
            keys = Gtk.EventControllerKey()
            keys.connect(
                "key-pressed", lambda _, k, *a: k == Gdk.KEY_Escape and (self.close() or True)
            )
            self.add_controller(keys)
            self.fill()
            self.later(self.full, "battery")
            self.later(self.plays, "media", "look")

        def card(self, color, *inside, sticker=None):
            box = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL,
                spacing=10,
                css_classes=["card", *([color] if color else [])],
                hexpand=True,
            )
            for x in inside:
                box.append(x)
            if sticker:  # beside the first line
                first = inside[0]
                box.remove(first)
                p = Gtk.Image.new_from_file(str(asone.HERE / f"docs/stickers/{sticker}.png"))
                p.set_pixel_size(64)
                line = Gtk.Box(spacing=14)
                line.append(p)
                first.set_hexpand(True)
                first.set_valign(Gtk.Align.CENTER)
                line.append(first)
                box.prepend(line)
            self.page.append(box)

        def finger(self, write=True):
            on = self.switch.get_active()
            if write:
                try:
                    asone.settle(phone_mouse=True if on else None)
                except (OSError, ValueError):
                    self.says(
                        {"wrong": "The settings file has a mistake in it, so nothing was changed."}
                    )
            self.hint.set_text(
                "On. Open “Mouse, music & more”\nin Athena on the phone."
                if on
                else "Switch it on, then the phone\ncan move this pointer and type."
            )

        def words(self, text, kind):
            return Gtk.Label(label=text, xalign=0, wrap=True, css_classes=[kind])

        def row(self, *buttons):
            box = Gtk.Box(spacing=8)
            for text, do in buttons:
                b = Gtk.Button(label=text, css_classes=["go"])
                b.connect("clicked", lambda _, do=do: do())
                box.append(b)
            return box

        def later(self, then, *args):
            threading.Thread(
                target=lambda: GLib.idle_add(lambda a=ask(*args): then(a) and False), daemon=True
            ).start()

        def says(self, a):
            """True when it went wrong."""
            self.wrong.set_text(a.get("wrong") or "")
            self.wrong.set_visible(bool(a.get("wrong")))
            return bool(a.get("wrong"))

        def full(self, a):
            if not self.says(a) and percent(a):
                self.battery.set_text(f"Battery {percent(a)}")
                self.bar.set_fraction(a["percent"] / 100)
                self.bar.set_visible(True)

        def plays(self, a):
            if a.get("wrong"):
                self.song.set_text("")
                return
            self.song.set_text(
                f"{a.get('title') or a.get('app') or 'Something'}{'' if a.get('playing') else ' (paused)'}"
                if a.get("app")
                else "Nothing"
            )

        def press(self, do):
            self.later(lambda a: self.says(a) or self.plays(a), "media", do)

        def ring(self):
            subprocess.Popen([python, str(asone.HERE / "asone.py"), "find"], start_new_session=True)

        def files(self):
            def got(d, r):
                try:
                    l = [f.get_path() for f in d.open_multiple_finish(r) if f.get_path()]
                except GLib.Error:
                    return  # nothing was picked
                if l:
                    subprocess.Popen(
                        [python, str(asone.HERE / "post.py"), *l], start_new_session=True
                    )

            Gtk.FileDialog(title="Send to the phone").open_multiple(self, None, got)

        def add(self):
            name, line = self.what.get_text().strip(), self.line.get_text().strip()
            if not name or not line:
                return
            if self.kept(name, line):
                self.what.set_text("")
                self.line.set_text("")

        def kept(self, name, line):
            try:
                keep(name, line)
            except (OSError, ValueError):
                self.says(
                    {"wrong": "The settings file has a mistake in it, so nothing was changed."}
                )
                return False
            self.fill()
            return True

        def fill(self):
            while c := self.list.get_first_child():
                self.list.remove(c)
            for name, line in commands().values():
                row = self.row(("Remove", lambda name=name: self.kept(name, "")))
                label = self.words(f"{name}: {line}", "plain")
                label.set_hexpand(True)
                row.prepend(label)
                row.get_last_child().add_css_class("small")
                self.list.append(row)

    app = Adw.Application(application_id="in.grabthrow.Phone")

    def open_(a):
        if w := a.get_active_window():
            return w.present()
        css = Gtk.CssProvider()
        css.load_from_data(STYLE, -1)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 600)
        Window(a).present()

    app.connect("activate", open_)
    return app.run([])


if __name__ == "__main__":
    if sys.argv[1:] == ["battery"]:
        print(json.dumps(phone("battery")))
    elif sys.argv[1:2] == ["media"] and sys.argv[2:] in (["look"], *([k] for k in PRESS)):
        print(json.dumps(phone("media", sys.argv[2])))
    elif sys.argv[1:] == ["allow"]:
        allow()
    elif not sys.argv[1:]:
        sys.exit(window())
    else:
        print(__doc__)
        sys.exit(2)
