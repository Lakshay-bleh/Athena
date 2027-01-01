"""Desktops that run on X11: Cinnamon, XFCE, MATE, LXQt, Plasma on X11, i3 and others. They all
follow the same rules for windows (EWMH), which libwnck speaks."""

import os
import re
import subprocess
import sys
import threading
from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from athena.desks.base import Desk, run

try:
    gi.require_version("Wnck", "3.0")
    from gi.repository import Wnck
except (ValueError, ImportError):
    Wnck = None

MODS = {"<super>": 64, "<ctrl>": 4, "<control>": 4, "<primary>": 4, "<alt>": 8, "<shift>": 1}
CINNAMON = "org.cinnamon.desktop.keybindings"


def main_thread(f):
    """libwnck and GDK may only be asked from GTK's own thread."""

    def go(*a):
        if threading.current_thread() is threading.main_thread():
            return f(*a)
        box, done = [None], threading.Event()

        def there():
            try:
                box[0] = f(*a)
            finally:
                done.set()
            return False

        GLib.idle_add(there)
        done.wait(3)
        return box[0]

    return go


def now():
    from gi.repository import GdkX11

    return GdkX11.x11_get_server_time(Gdk.get_default_root_window())


class X11(Desk):
    name = "X11"
    layered = False

    def __init__(self):
        super().__init__()
        self.calls, self.seen, self.answers = lambda which: None, {}, {}
        if not Wnck:
            return
        # so that window managers take a request to close or activate seriously
        Wnck.set_client_type(Wnck.ClientType.PAGER)
        self.screen = Wnck.Screen.get_default()
        self.screen.force_update()
        self.screen.connect(
            "active-window-changed",
            lambda s, _old: s.get_active_window() and self.changed(s.get_active_window().get_xid()),
        )
        self.side = subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("xside.py"))],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        threading.Thread(target=self.listen, daemon=True).start()

    def missing(self):
        return [] if Wnck else ["libwnck"]

    def listen(self):
        for line in self.side.stdout:
            do, name = line.split()
            if do == "press":
                self.calls(name)
            elif name in self.answers:
                self.answers[name][0] = do == "grabbed"
                self.answers[name][1].set()

    def order(self, *words):
        try:
            self.side.stdin.write(" ".join(map(str, words)) + "\n")
            self.side.stdin.flush()
            return True
        except OSError:
            return False

    def shadow(self, xid):
        """GTK windows count their own shadow; it is told here."""
        if xid not in self.seen:
            n = re.findall(
                r"\d+",
                (
                    run("xprop", "-id", str(xid), "-notype", "_GTK_FRAME_EXTENTS", wait=1)[1].split(
                        "="
                    )
                    + [""]
                )[1],
            )
            self.seen[xid] = [int(v) for v in n] if len(n) == 4 else [0] * 4
        return self.seen[xid]

    def win(self, w):
        k = Gdk.Display.get_default().get_monitor(0).get_scale_factor()
        x, y, wide, high = w.get_geometry()
        left, right, top, bottom = (0, 0, 0, 0) if w.is_maximized() else self.shadow(w.get_xid())
        return {
            "key": w.get_xid(),
            "title": w.get_name() if w.has_name() else "",
            "cls": w.get_class_group_name() or "",
            "id": "",
            "pid": w.get_pid(),
            "rect": tuple(
                v / k for v in (x + left, y + top, wide - left - right, high - top - bottom)
            ),
        }

    @staticmethod
    def real(w):
        return (
            w.get_window_type() in (Wnck.WindowType.NORMAL, Wnck.WindowType.DIALOG)
            and not w.is_minimized()
            and not w.is_skip_tasklist()
            and w.get_pid() != os.getpid()
        )

    @main_thread
    def windows(self):
        self.screen.force_update()
        here = self.screen.get_active_workspace()
        all = [
            w
            for w in reversed(self.screen.get_windows_stacked())
            if self.real(w) and (not here or w.is_visible_on_workspace(here))
        ]
        top = self.screen.get_active_window()
        return [{**self.win(w), "front": w == top} for w in sorted(all, key=lambda w: w != top)]

    @main_thread
    def front(self):
        """A dialog, such as "Save as", belongs to the window behind it."""
        self.screen.force_update()
        top, all = self.screen.get_active_window(), self.windows()
        for _ in range(5):
            up = top and top.get_transient()
            if not up or not self.real(up):
                break
            top = up
        return self.win(top) if top and self.real(top) else all[0] if all else None

    @main_thread
    def picture(self, win, path):
        root = Gdk.get_default_root_window()
        x, y, wide, high = (int(v) for v in win["rect"])
        x0, y0 = max(0, x), max(0, y)
        wide, high = min(root.get_width(), x + wide) - x0, min(root.get_height(), y + high) - y0
        pic = wide > 0 and high > 0 and Gdk.pixbuf_get_from_window(root, x0, y0, wide, high)
        if not pic:
            return False
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600))
        return pic.savev(str(path), "png", ["compression"], ["1"])

    def see_through(self, win, on):
        if not Gdk.Screen.get_default().is_composited():
            return False  # nothing can be seen through here, so it stays
        return self.order("hide" if on else "show", win["key"])

    @main_thread
    def close(self, win):
        w = Wnck.Window.get(win["key"])
        if w:
            w.close(now())
        return bool(w)

    @main_thread
    def activate(self, win):
        w = Wnck.Window.get(win["key"])
        if w:
            w.activate(now())
        return bool(w)

    def close_tab(self, win):
        import time

        self.activate(win)
        for _ in range(50):
            time.sleep(0.06)
            top = (self.windows() or [{}])[0]
            if top.get("key") == win["key"] and top.get("front"):
                time.sleep(0.06)
                return self.order("tab")
        return False

    # ---- shortcuts

    def bind(self, all, call):
        self.calls = call
        if "cinnamon" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower():
            return self.in_cinnamon(all)
        good = True
        for which, short in all.items():
            mods, key = 0, short
            for m in re.findall(r"<\w+>", short):
                mods, key = mods | MODS.get(m.lower(), 0), key.replace(m, "")
            if not key:
                continue
            a = self.answers[which] = [False, threading.Event()]
            self.order("grab", which, mods, key)
            a[1].wait(2)
            good &= a[0]
        return good

    @staticmethod
    def in_cinnamon(all):
        """Cinnamon keeps the Super key to itself, so the shortcut goes in its own list: Settings,
        Keyboard, Shortcuts, Custom."""
        from athena.desks import ask

        s = Gio.Settings.new(CINNAMON)
        names = s.get_strv("custom-list")
        for which, short in all.items():
            name = f"athena-{which}"
            one = Gio.Settings.new_with_path(
                CINNAMON + ".custom-keybinding",
                f"/org/cinnamon/desktop/keybindings/custom-keybindings/{name}/",
            )
            if not short:
                if name in names:
                    names.remove(name)
                    one.reset("binding")
                continue
            if one.get_strv("binding") and name in names:
                continue  # changed by you in Cinnamon's settings, perhaps
            one.set_string(
                "name",
                "Athena"
                + {
                    "send": ": throw without a hand",
                    "fetch": ": fetch without a hand",
                    "keys": ": type on the phone",
                    "mirror": ": phone's screen",
                }.get(which, ""),
            )
            one.set_string("command", ask.order(which))
            one.set_strv("binding", [short])
            names.append(name)
        s.set_strv("custom-list", names)
        Gio.Settings.sync()
        return True

    def stop(self):
        try:
            self.side.stdin.close()
        except (OSError, AttributeError):
            pass


class XClipboard:
    def __init__(self, noted):
        self.c = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self.mine = False
        self.id = self.c.connect("owner-change", lambda *_: self.told(noted))

    def told(self, noted):
        if not self.mine:
            noted()
        self.mine = False

    def stop(self):
        self.c.disconnect(self.id)

    def ask(self, what, *a):
        """From another thread than GTK's; some programs never answer."""
        box, done = [None], threading.Event()

        def got(_c, data):
            box[0] = data
            done.set()

        GLib.idle_add(lambda: what(*a, got) and False)
        done.wait(0.7)
        return box[0]

    def types(self):
        box, done = [[]], threading.Event()

        def got(_c, atoms, *_):
            box[0] = [a.name() for a in atoms or []]
            done.set()

        GLib.idle_add(lambda: self.c.request_targets(got) and False)
        done.wait(0.7)
        return box[0]

    def get(self, kind):
        d = self.ask(self.c.request_contents, Gdk.Atom.intern(kind, False))
        return d.get_data() or b"" if d else b""

    def text(self):
        return self.ask(self.c.request_text)

    def put(self, text):
        self.mine = True
        self.c.set_text(text, -1)
        return True
