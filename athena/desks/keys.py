"""This keyboard and mouse on the phone, on every desktop but GNOME: python3 desks/keys.py. Started
again, it ends.
A program of its own, so whatever goes wrong here, the keyboard is this computer's again as soon as
it is gone.
On Plasma 6, Sway and Hyprland the keyboard comes over the layer shell (its "exclusive" keyboard),
on X11 by a grab of the seat. python3 desks/keys.py check: says what is missing."""

import fcntl
import json
import os
import signal
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[0] = str(HERE)
from athena import keyed
from athena import locked
from athena.desks.__main__ import RUN, SETTINGS, which


def tell(text):
    subprocess.run(["notify-send", "-e", "-a", "Athena", "Athena", text], stderr=subprocess.DEVNULL)


def lack():
    """Why this desktop can't do it, for a person. None when it can."""
    name, why = which()
    if not name:
        return "GNOME does this with its own add-on" if "GNOME" in why else why
    os.environ["GDK_BACKEND"] = "x11" if name == "x11" else "wayland"
    try:
        from athena.desks.card import layer_shell
        from gi.repository import Gtk
    except (ImportError, ValueError):
        return "GTK 3 for Python is missing"
    if not Gtk.init_check([])[0]:
        return "there is no screen"
    if name != "x11" and not layer_shell():
        return "gtk-layer-shell is missing. Run install.sh once more"


class Window:
    def __init__(self, p):
        self.p, self.why, self.win, self.how, self.open = p, "", None, keyed.HOW, True
        self.hand = keyed.Keyed(self.say, self.end)

    def say(self, m):
        try:
            self.p.stdin.write(json.dumps(m) + "\n")
            self.p.stdin.flush()
        except (OSError, ValueError):
            self.end()

    def end(self, why=""):
        """The keyboard is this computer's again at once, whatever the program or the phone are
        doing."""
        from gi.repository import Gdk, Gtk

        if not self.open:
            return
        self.open, self.why = False, why
        if self.win:
            Gdk.Display.get_default().get_default_seat().ungrab()
            self.win.destroy()
        try:
            self.p.stdin.close()
        except OSError:
            pass
        Gtk.main_quit()

    def hear(self, m):
        if not self.open:
            return False
        if m.get("t") == "on":
            self.take(m)
        elif m.get("t") == "over":
            self.end(m.get("text") or "")
        elif m.get("t") == "why":
            self.words(m.get("text") or "")
        return False

    def words(self, text):
        from gi.repository import GLib

        self.how = text
        if self.win:
            self.win.queue_draw()
        GLib.timeout_add(4000, lambda: self.usual() and False)

    def usual(self):
        self.how = keyed.HOW
        if self.open and self.win:
            self.win.queue_draw()

    def take(self, m):
        """The whole screen dims, with the phone's shape in the middle. The pointer in it is the
        pointer there."""
        from gi.repository import Gdk, GLib, Gtk
        from athena.desks.card import layer_shell

        self.text, self.ratio = m["text"], m.get("ratio")
        layers = layer_shell() if os.environ["GDK_BACKEND"] == "wayland" else None
        w = self.win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL if layers else Gtk.WindowType.POPUP)
        w.set_app_paintable(True)
        w.set_decorated(False)
        see = w.get_screen().get_rgba_visual()
        if see:
            w.set_visual(see)
        w.get_accessible().set_name("Keyboard and mouse are on the phone")
        E = Gdk.EventMask
        w.add_events(
            E.KEY_PRESS_MASK
            | E.KEY_RELEASE_MASK
            | E.POINTER_MOTION_MASK
            | E.BUTTON_PRESS_MASK
            | E.BUTTON_RELEASE_MASK
            | E.SCROLL_MASK
            | E.SMOOTH_SCROLL_MASK
        )
        if layers:
            layers.init_for_window(w)
            layers.set_namespace(w, "athena-keys")
            layers.set_layer(w, layers.Layer.OVERLAY)
            layers.set_exclusive_zone(w, -1)
            layers.set_keyboard_mode(w, layers.KeyboardMode.EXCLUSIVE)
            for e in (layers.Edge.LEFT, layers.Edge.RIGHT, layers.Edge.TOP, layers.Edge.BOTTOM):
                layers.set_anchor(w, e, True)
        else:
            g = (
                Gdk.Display.get_default().get_primary_monitor()
                or Gdk.Display.get_default().get_monitor(0)
            ).get_geometry()
            w.move(g.x, g.y)
            w.set_size_request(g.width, g.height)
        for name, do in (
            ("draw", self.draw),
            ("key-press-event", self.key),
            ("key-release-event", self.up),
            ("motion-notify-event", self.moved),
            ("button-press-event", self.button),
            ("button-release-event", self.button),
            ("scroll-event", self.wheel),
        ):
            w.connect(name, do)
        w.show_all()
        if not layers:
            self.tries = 0
            GLib.timeout_add(60, self.grab)
        GLib.timeout_add(50, lambda: self.open and (self.hand.tick() or True))

    def grab(self):
        """A menu that is still open has the keyboard, so it is tried for a second."""
        from gi.repository import Gdk

        if not self.open:
            return False
        got = (
            Gdk.Display.get_default()
            .get_default_seat()
            .grab(self.win.get_window(), Gdk.SeatCapabilities.ALL, True, None, None, None)
            == Gdk.GrabStatus.SUCCESS
        )
        self.tries += 1
        if not got and self.tries > 16:
            self.end("Something else has the keyboard. Close it and try again.")
        return not got and self.open

    def draw(self, w, cr):
        import cairo
        from athena.desks.card import rounded

        W, H = w.get_allocated_width(), w.get_allocated_height()
        self.hand.box = x, y, wide, high = keyed.shape(W, H, self.ratio)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0.11, 0.08, 0.10, 0.72)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        rounded(cr, x, y, wide, high, 30)
        cr.set_source_rgba(1, 0.965, 0.945, 0.1)
        cr.fill_preserve()
        cr.set_source_rgb(1, 0.616, 0.71)
        cr.set_line_width(4)
        cr.stroke()
        cr.set_source_rgb(1, 0.965, 0.945)
        cr.select_font_face("Patrick Hand")
        for text, size, at in ((self.text, 30, y - 30), (self.how, 20, y + high + 42)):
            cr.set_font_size(size)
            cr.move_to((W - cr.text_extents(text).width) / 2, at)
            cr.show_text(text)
        return True

    def key(self, _w, e):
        from gi.repository import Gdk

        M, c = Gdk.ModifierType, Gdk.keyval_to_unicode(e.keyval)
        self.hand.key(
            Gdk.keyval_name(e.keyval) or "",
            chr(c) if c else "",
            bool(e.state & M.CONTROL_MASK),
            bool(e.state & (M.MOD1_MASK | M.SUPER_MASK | M.MOD4_MASK)),
        )
        return True

    def up(self, _w, e):
        from gi.repository import Gdk

        self.hand.up(Gdk.keyval_name(e.keyval) or "")
        return True

    def moved(self, _w, e):
        self.hand.move(e.x, e.y)
        return True

    def button(self, _w, e):
        from gi.repository import Gdk

        if e.type in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.BUTTON_RELEASE):
            self.hand.button(e.button, e.type == Gdk.EventType.BUTTON_PRESS, e.x, e.y)
        return True

    def wheel(self, _w, e):
        from gi.repository import Gdk

        D = Gdk.ScrollDirection
        if e.direction == D.SMOOTH:
            _, right, down = e.get_scroll_deltas()
        else:
            right, down = {D.LEFT: (-1, 0), D.RIGHT: (1, 0), D.UP: (0, -1), D.DOWN: (0, 1)}[
                e.direction
            ]
        self.hand.wheel(e.x, e.y, right, down)
        return True


def main():
    why = lack()
    if sys.argv[1:] == ["check"]:
        print(why or "ready")
        return
    if why:
        return tell(f"The phone can't have this keyboard here: {why}.")
    if locked.now():
        return
    RUN.mkdir(mode=0o700, parents=True, exist_ok=True)
    one = open(RUN / "keys.lock", "a+")
    try:
        fcntl.flock(one, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:  # it is on, so this ends it
        one.seek(0)
        if (n := one.read().strip()).isdigit():
            os.kill(int(n), signal.SIGTERM)
        return
    one.truncate(0)
    one.write(str(os.getpid()))
    one.flush()
    from gi.repository import GLib, Gtk

    home = (
        Path((SETTINGS / "folder").read_text().strip()) if (SETTINGS / "folder").exists() else HERE
    )
    try:
        p = subprocess.Popen(
            [
                os.environ.get("ATHENA_PYTHON") or str(home / ".venv/bin/python"),
                str(home / "keys.py"),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except OSError:
        return tell("Athena isn't complete here. Run install.sh once more.")
    w = Window(p)

    def read():
        for l in p.stdout:
            try:
                GLib.idle_add(w.hear, json.loads(l))
            except ValueError:
                pass
        GLib.idle_add(lambda: w.end() and False)

    threading.Thread(target=read, daemon=True).start()
    locked.watch(
        lambda: GLib.idle_add(
            lambda: (
                w.end("This computer was locked, so the phone doesn't have the keyboard any more.")
                and False
            )
        ),
        over=lambda: not w.open,
    )
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, s, lambda: w.end() and False)
    Gtk.main()
    if w.why:
        tell(w.why)


if __name__ == "__main__":
    main()
