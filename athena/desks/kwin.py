"""Plasma 6 on Wayland, through a KWin script (develop.kde.org/docs/plasma/kwin/api) that lives as
long as this program. It tells what is in front over
D-Bus; what KWin has to do for us is a script of one line each time, because a running script can't
be spoken to."""

import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

from gi.repository import Gio, GLib

from athena import ROOT
from athena.desks import kwin_keys
from athena.desks.base import Desk, Guard, run

HERE = "in.grabthrow.Desk"
PATH = "/in/grabthrow/Desk"
XML = f"<node><interface name='{HERE}'><method name='Windows'><arg type='s' direction='in'/></method><method name='Press'><arg type='s' direction='in'/></method></interface></node>"
SEEN = """
function told(w) { const r = w.frameGeometry; return {key: String(w.internalId), title: String(w.caption), cls: String(w.resourceClass), id: String(w.desktopFileName), pid: w.pid,
    front: w === workspace.activeWindow, up: w.transientFor ? String(w.transientFor.internalId) : "", rect: [r.x, r.y, r.width, r.height]}; }
function say(why) {
    const here = workspace.stackingOrder.filter((w) => w && (w.normalWindow || w.dialog) && !w.minimized && !w.skipTaskbar && (w.onAllDesktops || w.desktops.includes(workspace.currentDesktop)));
    callDBus("%s", "%s", "%s", "Windows", JSON.stringify({why: why, all: here.reverse().map(told)}));
}
""" % (HERE, PATH, HERE)
STAY = (
    SEEN
    + """
workspace.windowActivated.connect(() => say("front"));
for (const [name, words, keys] of %s) registerShortcut("athena-" + name, words, keys, () => { say("press"); callDBus("%s", "%s", "%s", "Press", name); });
say("start");
"""
)
ONE = """for (const w of workspace.stackingOrder) if (String(w.internalId) === %s) { %s }"""
WORDS = {
    "throw": "Athena",
    "send": "Athena: throw without a hand",
    "fetch": "Athena: fetch without a hand",
    "keys": "Athena: type on the phone",
    "mirror": "Athena: phone's screen",
}


def load(con, text, name, stay=False):
    """Runs a script inside KWin. Without stay it is taken out again at once."""
    f = tempfile.NamedTemporaryFile(
        "w", suffix=".js", dir=Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp"), delete=False
    )
    with f:
        f.write(text)
    ask = lambda path, face, what, a: con.call_sync(
        "org.kde.KWin", path, face, what, a, None, Gio.DBusCallFlags.NONE, 3000, None
    )
    try:
        ask("/Scripting", "org.kde.kwin.Scripting", "unloadScript", GLib.Variant("(s)", (name,)))
        n = ask(
            "/Scripting",
            "org.kde.kwin.Scripting",
            "loadScript",
            GLib.Variant("(ss)", (f.name, name)),
        ).unpack()[0]
        if n < 0:
            return False
        ask(f"/Scripting/Script{n}", "org.kde.kwin.Script", "run", None)
        if not stay:
            ask(
                "/Scripting", "org.kde.kwin.Scripting", "unloadScript", GLib.Variant("(s)", (name,))
            )
        return True
    except GLib.Error as e:
        print("KWin", e.message, flush=True)
        return False
    finally:
        os.unlink(f.name)


class KWin(Desk):
    name = "Plasma"

    def __init__(self):
        super().__init__()
        self.all, self.news, self.calls, self.n, self.guard = (
            [],
            threading.Condition(),
            lambda which: None,
            0,
            None,
        )
        ready = threading.Event()
        threading.Thread(target=self.serve, args=(ready,), daemon=True).start()
        ready.wait(5)

    def serve(self, ready):
        """On a thread of its own, so that an answer can arrive while the rest waits for it."""
        own = GLib.MainContext()
        own.push_thread_default()
        self.con = Gio.bus_get_sync(Gio.BusType.SESSION)

        def called(_c, _s, _p, _i, what, a, answer):
            answer.return_value(None)
            text = a.unpack()[0]
            if what == "Press":
                return self.calls(text)
            m = json.loads(text)
            with self.news:
                was, self.all = next((w["key"] for w in self.all if w["front"]), None), m["all"]
                self.n += 1
                self.news.notify_all()
            now = next((w["key"] for w in self.all if w["front"]), None)
            if now and now != was:
                self.changed(now)

        self.con.register_object(
            PATH, Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], called, None, None
        )
        Gio.bus_own_name_on_connection(
            self.con, HERE, Gio.BusNameOwnerFlags.REPLACE, lambda *_: ready.set(), None
        )
        GLib.MainLoop(own).run()

    def windows(self):
        with self.news:
            n = self.n
        load(self.con, SEEN + 'say("ask");', "athena-ask")
        with self.news:
            self.news.wait_for(lambda: self.n > n, 1)
        return sorted(
            ({**w, "rect": tuple(w["rect"])} for w in self.all), key=lambda w: not w["front"]
        )

    def front(self):
        all = self.windows()
        top = all[0] if all else None
        for _ in range(5):  # a dialog, such as "Save as", belongs to the window behind it
            up = top and next((w for w in all if w["key"] == top["up"]), None)
            if not up:
                break
            top = up
        return top

    def picture(self, win, path):
        """Of the window in front. Only programs that KWin knows may take pictures, so its own one
        is asked."""
        ok = run(
            "spectacle",
            "--background",
            "--nonotify",
            "--activewindow",
            "--output",
            str(path),
            wait=6,
        )[0]
        end = time.time() + 2
        while ok and time.time() < end and not (Path(path).exists() and Path(path).stat().st_size):
            time.sleep(0.03)
        if not Path(path).exists():
            return False
        Path(path).chmod(0o600)
        return True

    def tell(self, key, what):
        return load(self.con, ONE % (json.dumps(key), what), "athena-do")

    def see_through(self, win, on):
        if on:  # shown again even if this program is killed
            self.guard = Guard(
                sys.executable,
                "-c",
                "import sys; sys.path.insert(0, sys.argv[1]); from athena.desks import kwin; kwin.show(sys.argv[2])",
                str(ROOT),
                win["key"],
            )
        ok = self.tell(win["key"], f"w.opacity = {0 if on else 1};")
        if not on and self.guard:
            self.guard.let_go()
            self.guard = None
        return ok

    def close(self, win):
        return self.tell(win["key"], "w.closeWindow();")

    def activate(self, win):
        return self.tell(win["key"], "workspace.activeWindow = w;")

    def bind(self, all, call):
        self.calls = call
        return load(
            self.con,
            STAY
            % (
                json.dumps([[k, WORDS[k], kwin_keys(v)] for k, v in all.items() if v]),
                HERE,
                PATH,
                HERE,
            ),
            "athena",
            stay=True,
        )

    def stop(self):
        try:
            self.con.call_sync(
                "org.kde.KWin",
                "/Scripting",
                "org.kde.kwin.Scripting",
                "unloadScript",
                GLib.Variant("(s)", ("athena",)),
                None,
                0,
                1000,
                None,
            )
        except GLib.Error:
            pass


def show(key):
    load(
        Gio.bus_get_sync(Gio.BusType.SESSION),
        ONE % (json.dumps(key), "w.opacity = 1;"),
        "athena-show",
    )
