"""Athena's one window: what is in it, and that leaving a page ends what the page began."""

import contextlib, io, json, os, runpy, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from athena import HERE, ROOT, checkup, data, home

ALL = {"linked": True, "pages": [], "name": "Pixel", "helper": True, "screen": True}


class List(unittest.TestCase):
    def test_everything_is_reached_from_the_first_page(self):
        shown = [n for _, _, names in home.GROUPS for n in names]
        behind = [n for n, p in home.PAGES.items() if p[3]]
        self.assertEqual(sorted(shown + behind), sorted([*home.PAGES, *home.DEEDS]))
        self.assertEqual({home.PAGES[n][3] for n in behind}, {"connect"})

    def test_each_has_its_sticker_and_its_module(self):
        for name, (text, picture, *module) in {**home.PAGES, **home.DEEDS}.items():
            with self.subTest(name):
                self.assertTrue(data("stickers/" + picture).is_file())
                if module and module[0]:
                    self.assertIn("def window(Page", (HERE / f"{module[0]}.py").read_text())

    def test_the_old_ways_in_lead_to_their_page(self):
        for cmd, page in (
            (["meet.py"], "connect"),
            (["iphone.py"], "iphone"),
            (["direct.py", "pair"], "wireless"),
            (["mine.py"], "signs"),
            (["recent.py"], "recent"),
            (["remote.py"], "phone"),
            (["booklet.py"], "notes"),
        ):
            with (
                self.subTest(cmd[0]),
                mock.patch.object(home, "main", return_value=0) as main,
                mock.patch.object(sys, "argv", [str(ROOT / cmd[0]), *cmd[1:]]),
                mock.patch.dict(os.environ, ATHENA_ALONE="1"),
            ):
                with self.assertRaises(SystemExit) as end:
                    runpy.run_path(str(ROOT / cmd[0]), run_name="__main__")
                self.assertEqual(end.exception.code, 0)
                main.assert_called_once_with(["--page", page])

    def test_a_wrong_page_ends_before_any_window(self):
        with (
            mock.patch.object(home, "app") as app,
            contextlib.redirect_stderr(io.StringIO()) as said,
            self.assertRaises(SystemExit),
        ):
            home.main(["--page", "nowhere"])
        app.assert_not_called()
        self.assertIn("nowhere", said.getvalue())


class State(unittest.TestCase):
    def test_one_thing_at_a_time(self):
        opens = lambda answer=None, **other: (home.missing({**ALL, **other}, answer) or [None])[-1]
        self.assertIsNone(opens())
        self.assertIsNone(opens({"percent": 80}))
        self.assertEqual(opens(linked=False, helper=False, screen=False), "connect")
        self.assertEqual(opens(helper=False, screen=False), "check")
        self.assertEqual(opens({"wrong": "no"}, screen=False), "ask")
        self.assertEqual(opens(screen=False), "wireless")
        self.assertIsNone(opens(linked=False, pages=["iPad"], screen=False))
        for a in ({}, {"linked": False}, {"helper": False}, {"screen": False}):
            one = home.missing({**ALL, **a})
            self.assertTrue(one is None or one[2] in home.PAGES)

    def test_the_laptops_own_battery(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.assertEqual(home.battery(d), "")
            for name, files in (
                ("AC", {"type": "Mains"}),
                ("A-mouse", {"type": "Battery", "scope": "Device", "capacity": "5"}),
                ("BAT1", {"type": "Battery", "capacity": "64", "status": "Charging"}),
            ):
                (d / name).mkdir()
                for k, v in files.items():
                    (d / name / k).write_text(v + "\n")
            self.assertEqual(home.battery(d), "64%, charging")


class Check(unittest.TestCase):
    def test_only_what_heal_says(self):
        say = lambda **m: json.dumps({"t": "step", "device": "laptop", **m})
        lines = ["noise", "[1]", say(state="ok", text="A"), say(state="odd", text="B")]
        self.assertEqual(
            list(checkup.steps([*lines, say(state="you")])), [("ok", "A"), ("you", "")]
        )

    def test_what_it_comes_to(self):
        for states, whole, words in (
            (["ok", "tip"], True, "Everything works"),
            (["ok", "fixed"], True, "Repaired"),
            (["ok", "fixed", "you"], True, "One thing is for you"),
            (["you", "you"], True, "2 things are for you"),
            (["ok"], False, "The check didn't finish"),
            ([], True, "The check didn't finish"),
            (["tip"], True, "Not now"),
        ):
            self.assertEqual(checkup.summary(states, whole), words)


def shows():
    """Whether this computer can draw the window without a screen."""
    gtk = "import gi; gi.require_version('Adw', '1'); from gi.repository import Adw; Adw.Breakpoint"
    return (
        all(shutil.which(c) for c in ("gtk4-broadwayd", "dbus-run-session"))
        and Path("/usr/bin/python3").exists()
        and subprocess.run(["/usr/bin/python3", "-c", gtk], capture_output=True).returncode == 0
    )


# writes down when it starts and when whoever started it lets go of it
STAND_IN = """#!/usr/bin/python3
import json, os, sys
name = sys.argv[2]
note = lambda w: open(os.environ["RAN"], "a").write(f"{w} {name}\\n")
if name in ("meet.py", "iphone.py", "mine.py"):
    note("start"); print(json.dumps({"t": "ready"}), flush=True); sys.stdin.read(); note("end")
"""

BEGIN = """
import os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
from athena import direct, home
from pathlib import Path
asked = []
direct.seen = lambda kind: asked.append(kind) or time.sleep(.05) or {}
app = home.app()
from gi.repository import Adw, GLib, Gtk
ran = lambda: Path(os.environ["RAN"]).read_text().split("\\n")[:-1]
def until(good, most=10):
    end = time.monotonic() + most
    while not good() and time.monotonic() < end:
        GLib.MainContext.default().iteration(False); time.sleep(.005)
    assert good(), (ran(), [p.called for p in w.stack()])
def press(where, text):
    c = where.get_first_child()
    while c:
        if isinstance(c, Gtk.Button) and c.get_label() == text: return c.emit("clicked") or True
        if press(c, text): return True
        c = c.get_next_sibling()
app.register(None)
Gtk.Settings.get_default().set_property("gtk-enable-animations", False)
w = app.window(); w.present()
names = lambda: [p.called for p in w.stack()]
"""


@unittest.skipUnless(shows(), "needs libadwaita 1.4 and GTK's broadway")
class Window(unittest.TestCase):
    """The real window in a home of its own, drawn for nobody. What Athena's own Python would do is a
    stand-in."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name)
        (self.home / "ran").touch()
        (self.home / "python").write_text(STAND_IN)
        (self.home / "python").chmod(0o755)
        self.env = {
            "PATH": "/usr/bin:/bin",
            "HOME": d.name,
            "XDG_RUNTIME_DIR": d.name,
            "ATHENA_PYTHON": f"{d.name}/python",
            "RAN": f"{d.name}/ran",
            "GDK_BACKEND": "broadway",
            "BROADWAY_DISPLAY": ":5",
            "GSETTINGS_BACKEND": "memory",
            "ADW_DISABLE_PORTAL": "1",
            "GDK_DEBUG": "no-portals",
            "GIO_USE_VFS": "local",
        }
        screen = subprocess.Popen(
            ["gtk4-broadwayd", f"--unixsocket={d.name}/web", ":5"],
            env=self.env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.addCleanup(screen.wait)
        self.addCleanup(screen.terminate)
        end = time.monotonic() + 5
        while not (self.home / "broadway6.socket").exists() and time.monotonic() < end:
            time.sleep(0.02)

    def run_(self, code):
        r = subprocess.run(
            ["dbus-run-session", "--", "/usr/bin/python3", "-c", BEGIN + code, str(ROOT)],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(r.returncode, 0, r.stderr[-2500:])

    def test_leaving_a_page_ends_what_it_began(self):
        self.run_("""
w.open("connect"); assert names() == ["connect"]
until(lambda: ran() == ["start meet.py"])
w.open("android"); assert names() == ["connect"], "its old name; it goes on"
w.open("iphone"); until(lambda: {"end meet.py", "start iphone.py"} <= set(ran())), "no code behind another page"
w.nav.pop(); until(lambda: ran().count("start meet.py") == 2); assert names() == ["connect"]
w.nav.pop(); until(lambda: ran().count("end meet.py") == 2); assert names() == []
w.open("iphone"); until(lambda: ran().count("start iphone.py") == 2)
w.open("notes"); until(lambda: ran().count("end iphone.py") == 2); assert names() == ["notes"]
w.open("signs"); assert names() == ["signs"]
press(w.nav.get_visible_page(), "Teach a sign"); until(lambda: "start mine.py" in ran())
assert "end mine.py" not in ran(); w.nav.get_visible_page().close(); until(lambda: "end mine.py" in ran())
w.open("wireless"); until(lambda: len(asked) > 2); page = w.nav.get_visible_page()
page.close(); page.close(); assert names() == ["connect"], "twice is once"
n = len(asked); time.sleep(.3); assert len(asked) <= n + 1, "nobody waits for the phone any more"
""")

    def test_closing_the_window_ends_the_page_too(self):
        self.run_("""
w.open("connect"); until(lambda: ran() == ["start meet.py"])
w.close(); until(lambda: ran()[1:] == ["end meet.py"])
""")

    def test_every_page_opens(self):
        self.run_("""
for n in home.PAGES:
    w.open(n); assert w.nav.get_visible_page().called == n, n
""")

    def test_a_second_start_uses_the_window_that_is_open(self):
        self.run_("""
p = subprocess.Popen(["/usr/bin/python3", sys.argv[1] + "/athena", "recent"])
until(lambda: p.poll() is not None)
assert p.returncode == 0 and names() == ["recent"] and len(app.get_windows()) == 1
p = subprocess.Popen(["/usr/bin/python3", sys.argv[1] + "/mine.py"])
until(lambda: p.poll() is not None)
assert p.returncode == 0 and names() == ["signs"] and len(app.get_windows()) == 1
""")

    def test_a_page_that_cannot_open_says_so(self):
        self.run_("""
said = []; w.says = said.append
sys.modules["athena.mine"] = None
w.open("signs"); assert names() == [] and "My hand signs" in said[0], said
""")


if __name__ == "__main__":
    unittest.main()
