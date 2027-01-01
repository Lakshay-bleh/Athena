"""python3 desks: hears the shortcut and draws. python3 desks check: says what this desktop can do
and what is missing."""

import fcntl
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[0] = str(HERE)

ENV = os.environ
RUN = Path(ENV.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "grab-throw"
SETTINGS = Path(ENV.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "grab-throw"
NOT = "Athena can't run on this desktop yet: {}. It works on GNOME 46 or newer, Plasma 6, Cinnamon, XFCE, MATE and other X11 desktops, Sway and Hyprland."


def which():
    """The name of the part that fits, or why there is none."""
    here, wayland = (
        ENV.get("XDG_CURRENT_DESKTOP", "").lower(),
        ENV.get("WAYLAND_DISPLAY") or ENV.get("XDG_SESSION_TYPE") == "wayland",
    )
    if ENV.get("SWAYSOCK"):
        return "sway", None
    if ENV.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hypr", None
    if "gnome" in here:
        return None, "GNOME has its own add-on, see install.sh"
    if wayland and "kde" in here:
        return (
            ("kwin", None)
            if ENV.get("KDE_SESSION_VERSION", "6") == "6"
            else (None, 'Plasma 5 on Wayland; choose "Plasma (X11)" when you log in')
        )
    if wayland:
        return (
            None,
            f"{ENV.get('XDG_CURRENT_DESKTOP') or 'it'} on Wayland; an X11 session of it works",
        )
    if ENV.get("DISPLAY"):
        return "x11", None
    return None, "there is no screen"


def desk():
    name, why = which()
    if not name:
        sys.exit(NOT.format(why))
    if name == "x11":
        ENV["GDK_BACKEND"] = "x11"
        from athena.desks.x11 import X11 as D
    else:
        ENV["GDK_BACKEND"] = "wayland"
    if name == "sway":
        from athena.desks.sway import Sway as D
    if name == "hypr":
        from athena.desks.hypr import Hypr as D
    if name == "kwin":
        from athena.desks.kwin import KWin as D
    return D


def shortcuts():
    """~/.config/grab-throw/desk.json, for example {"throw": "<Super><Shift>g", "send": "", "fetch":
    "", "keys": "", "mirror": ""}. In Plasma Meta+G is taken by its own grid of desktops."""
    all = {
        "throw": "<Super><Shift>g"
        if "kde" in ENV.get("XDG_CURRENT_DESKTOP", "").lower()
        else "<Super>g",
        "send": "",
        "fetch": "",
        "keys": "",
        "mirror": "",
    }
    try:
        mine = json.loads((SETTINGS / "desk.json").read_text())
    except (OSError, ValueError):
        mine = {}
    return {k: str(mine.get(k, v)) for k, v in all.items()}


def missing(d):
    """What isn't installed, for a person."""
    import shutil
    from athena.desks.card import layer_shell

    out = list(d.missing())
    if d.layered and not layer_shell():
        out.append("gtk-layer-shell")
    if d.layered:
        out += [p for p, w in (("wl-paste", "wl-clipboard"),) if not shutil.which(p) for p in (w,)]
    if d.name in ("Sway", "Hyprland") and not shutil.which("grim"):
        out.append("grim")
    if d.name == "Plasma" and not shutil.which("spectacle"):
        out.append("spectacle")
    return out


def more():
    """What the two smaller things need here. Without them everything else works."""
    import shutil
    from athena.desks import keys

    why, scrcpy = keys.lack(), shutil.which("scrcpy")
    return [
        f"Type on the phone: {'ready' if not why else 'not here, ' + why}",
        f"Phone's screen: {'ready, once the phone is connected' if scrcpy and shutil.which('adb') else 'not yet, it needs ' + ('adb' if scrcpy else 'scrcpy')}",
    ]


class Athena:
    def __init__(self, d):
        from athena.desks.card import Cards

        self.desk, self.since, self.copied, self.lock, self.running = (
            d,
            time.monotonic(),
            None,
            threading.Lock(),
            0,
        )
        d.changed = lambda _key: setattr(self, "since", time.monotonic())
        if d.layered:
            from athena.desks.base import Clipboard
        else:
            from athena.desks.x11 import XClipboard as Clipboard
        self.clip = Clipboard(lambda: setattr(self, "copied", time.monotonic()))
        self.cards = Cards(d)
        self.apps = {}
        RUN.mkdir(parents=True, exist_ok=True)
        RUN.chmod(0o700)
        path = RUN / "card.sock"
        path.unlink(missing_ok=True)
        self.srv = socket.socket(socket.AF_UNIX)
        old = os.umask(0o177)
        self.srv.bind(str(path))
        os.umask(old)
        self.srv.listen(8)
        threading.Thread(target=self.serve, daemon=True).start()

    # ---- the line to throw.py

    def serve(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self.line, args=(c,), daemon=True).start()

    def draw(self, owner, m, wait=5):
        from gi.repository import GLib

        box, done = [False], threading.Event()

        def go():
            try:
                box[0] = self.cards.do(owner, m)
            except Exception as e:
                print("card", repr(e), flush=True)
            finally:
                done.set()
            return False

        # not higher: GDK would be stopped in the middle of reading from Wayland
        GLib.idle_add(go, priority=GLib.PRIORITY_DEFAULT)
        if wait:
            done.wait(wait)
        return box[0]

    def line(self, c):
        holds = False
        with c, c.makefile("r", encoding="utf-8") as f:
            try:
                for l in f:
                    try:
                        m = json.loads(l)
                    except ValueError:
                        m = {}
                    do = m.get("do")
                    if do == "press":
                        self.press(m.get("way"))
                        said = True
                    elif do == "awake":
                        from athena import locked

                        said = not locked.now()
                    elif do == "copy":
                        said = isinstance(m.get("text"), str) and self.put(m["text"])
                    elif do == "move":
                        self.draw(c, m, 0)
                        continue
                    elif do == "hello" and not holds:
                        holds = True
                        said = self.draw(c, m)
                    else:
                        # no paper plane here: the page just opens
                        said = not str(do).startswith("plane") and self.draw(c, m)
                    c.sendall(
                        (
                            json.dumps({"ok": bool(said), "motion": self.cards.stats()}) + "\n"
                        ).encode()
                    )
            except (OSError, ValueError):
                pass
        if holds:
            self.draw(c, {"do": "left"}, 0)

    def waiting(self):
        """What still waits for a device goes on waiting after a restart."""
        if not (
            Path(ENV.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "athena/waiting.json"
        ).exists():
            return
        home = (
            Path((SETTINGS / "folder").read_text().strip())
            if (SETTINGS / "folder").exists()
            else HERE
        )
        if (home / ".venv/bin/python").exists():
            subprocess.Popen(
                [str(home / ".venv/bin/python"), str(home / "later.py")],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )

    def put(self, text):
        from gi.repository import GLib

        ok = (
            self.clip.put(text)
            if self.desk.layered
            else GLib.idle_add(lambda: self.clip.put(text) and False)
        )
        time.sleep(0.15)
        self.copied = None  # it came from the phone, so it is no copy of the laptop's to throw next
        return bool(ok)

    # ---- the shortcut

    def press(self, way=None):
        threading.Thread(
            target=self.start, args=(None if way == "throw" else way,), daemon=True
        ).start()

    def start(self, way):
        if way in ("keys", "mirror"):  # each is a program of its own that a second press ends
            if way == "keys" and self.running:
                return
            try:
                subprocess.Popen(
                    [
                        sys.executable,
                        str(HERE / ("desks/keys.py" if way == "keys" else "mirror.py")),
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except OSError as e:
                print(way, "doesn't start", e, flush=True)
            return
        # two presses close together both count, one after the other: the second one cancels
        with self.lock:
            win = self.desk.front()
            stamp = time.time_ns()
            if not self.cards.m:
                self.cards.target = win
            home = (
                Path((SETTINGS / "folder").read_text().strip())
                if (SETTINGS / "folder").exists()
                else HERE
            )
            try:
                p = subprocess.Popen(
                    [
                        str(home / ".venv/bin/python"),
                        str(home / "throw.py"),
                        *([way] if way else []),
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    text=True,
                )
            except OSError as e:
                print("throw.py doesn't start", e, flush=True)
                return
            self.running += 1

            def ended():
                p.wait()
                self.running -= 1
                if not self.running:
                    self.draw(None, {"do": "sign"}, 0)  # no program, no camera, no sign

            threading.Thread(target=ended, daemon=True).start()

            # In three parts, so that a slow clipboard or a failed picture never hides what is in
            # front.
            def tell(f):
                try:
                    m = f()
                except Exception as e:
                    print("not told", repr(e), flush=True)
                    m = {"bad": repr(e)}
                try:
                    p.stdin.write(json.dumps(m) + "\n")
                    p.stdin.flush()
                except (OSError, ValueError):
                    pass  # it was cancelled

            front = (
                threading.Thread(target=self.shot, args=(win, stamp))
                if win and not self.cards.m
                else None
            )
            if front:
                self.taken = None
                front.start()
            tell(lambda: self.front(win))
            tell(lambda: {**self.clipboard(stamp), "told": True})
            if front:
                front.join(8)
            tell(lambda: {"shot": self.taken} if front and self.taken else {})
            try:
                p.stdin.close()
            except OSError:
                pass

    taken = None

    def shot(self, win, stamp):
        f = RUN / f"screen-{stamp}.png"
        if self.desk.picture(win, f):
            self.taken = self.cards.shot = str(f)
        else:
            self.cards.shot = None

    def app(self, win):
        """(the app's own name, its .desktop file) as GNOME would say."""
        cls = win["id"] or win["cls"]
        if cls not in self.apps:
            from gi.repository import Gio

            low, best = cls.lower(), None
            for a in Gio.AppInfo.get_all():
                own = (a.get_id() or "").removesuffix(".desktop").lower()
                if low and low in (own, (a.get_startup_wm_class() or "").lower()):
                    best = a
                    break
                if low and own.split(".")[-1] == low:
                    best = best or a
            self.apps[cls] = (best.get_name(), best.get_id()) if best else ("", "")
        return self.apps[cls]

    def front(self, win):
        win = win or {"title": "", "cls": "", "id": "", "pid": 0}
        name, file = self.app(win)
        return {
            "wm_class": win["cls"],
            "title": win["title"],
            "pid": win["pid"],
            "app": name,
            "app_id": file,
            "windows": [w["title"] for w in self.desk.windows()],
            "fresh": True,
        }

    def clipboard(self, stamp):
        kinds, out = self.clip.types(), {}
        if not any(kinds) or "x-kde-passwordManagerHint" in kinds:
            return out
        if self.copied:
            out = {
                "clip_age": time.monotonic() - self.copied,
                "copy_id": str(self.copied),
                "front_age": time.monotonic() - self.since,
            }
        if "text/uri-list" in kinds:
            out["clip_uris"] = [
                l
                for l in self.clip.get("text/uri-list").decode(errors="replace").splitlines()
                if l and not l.startswith("#")
            ]
        elif "image/png" in kinds:
            b = self.clip.get("image/png")
            if b:
                f = RUN / f"copied-{stamp}.png"
                with os.fdopen(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as o:
                    o.write(b)
                out["clip_image"] = str(f)
        else:
            out["clip_text"] = self.clip.text()
        return out


def leave():
    """For install.sh --remove: ends the running one and takes our shortcuts out of Cinnamon's
    list."""
    try:
        with open(RUN / "desk.lock") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except OSError:
                # held, so the number in it is that of the one running
                os.kill(int(f.read()), signal.SIGTERM)
    except (OSError, ValueError):
        pass
    if "cinnamon" in ENV.get("XDG_CURRENT_DESKTOP", "").lower():
        ENV["GDK_BACKEND"] = "x11"
        from athena.desks.x11 import X11

        X11.in_cinnamon({"throw": "", "send": "", "fetch": "", "keys": "", "mirror": ""})


def main():
    if sys.argv[1:] == ["keys"]:
        print(shortcuts()["throw"].replace("<", "").replace(">", "+"))
        return
    if sys.argv[1:] == ["quit"]:
        leave()
        return
    D = desk()
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk

    if not Gtk.init_check([])[0]:
        sys.exit("There is no screen to draw on.")
    if sys.argv[1:] == ["check"]:
        d = D()
        lack = missing(d)
        print(
            f"{d.name}: "
            + ("everything is there" if not lack else "still missing: " + ", ".join(lack))
        )
        d.stop()
        for text in more():
            print(text)
        sys.exit(bool(lack))
    RUN.mkdir(parents=True, exist_ok=True)
    only = open(RUN / "desk.lock", "a+")
    try:
        fcntl.flock(only, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("It runs already.")
    only.truncate(0)
    only.write(str(os.getpid()))
    only.flush()
    d = D()
    lack = missing(d)
    if lack:
        d.stop()
        sys.exit("Still missing: " + ", ".join(lack) + ". Run install.sh once more.")
    a = Athena(d)
    if not d.bind(shortcuts(), a.press):
        print(
            "A shortcut is taken by something else; choose another in",
            SETTINGS / "desk.json",
            flush=True,
        )
    print("ready on", d.name, flush=True)
    a.waiting()
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, s, lambda: Gtk.main_quit() or False)
    Gtk.main()
    a.cards.finish()
    a.clip.stop()
    d.stop()
    (RUN / "card.sock").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
