import configparser, json, os, shlex, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

from athena.desks import ask, hypr, kwin_keys, sway
from athena import ROOT
from athena.__main__ import WORDS


def leaf(id, **more):
    return {
        "id": id,
        "pid": id * 10,
        "type": "con",
        "name": f"w{id}",
        "app_id": "org.app",
        "rect": {"x": 1, "y": 2, "width": 3, "height": 4},
        "nodes": [],
        "floating_nodes": [],
        **more,
    }


# each was an app of its own once
OLD = "Book Check Recent Pair Meet IPhone Find News Keys Mine Mirror Phone".split()


class Shortcuts(unittest.TestCase):
    def test_each_desktop_gets_its_own_spelling(self):
        self.assertEqual(sway.keys("<Super><Shift>g"), "Mod4+Shift+g")
        self.assertEqual(kwin_keys("<Super><Shift>g"), "Meta+Shift+G")
        self.assertEqual(kwin_keys("<Super>F9"), "Meta+F9")

    def test_hyprland_old_and_new(self):
        for lua in (True, False):
            d = hypr.Hypr.__new__(hypr.Hypr)
            d.lua, d.bound, d.guard, d.was = lua, [], None, {}
            with mock.patch.object(hypr, "run", return_value=(True, "ok")) as run:
                self.assertTrue(d.bind({"throw": "<Super>g", "send": ""}, None))
                d.close({"key": "0xab"})
            said = [c.args for c in run.call_args_list]
            self.assertEqual(len(said), 2)  # no shortcut is made where none is set
            if lua:
                self.assertIn('hl.bind("SUPER + g", hl.dsp.exec_cmd(', said[0][2])
                self.assertEqual(said[1][2], 'hl.dsp.window.close({window="address:0xab"})')
            else:
                self.assertTrue(said[0][3].startswith("SUPER,g,exec,"))
                self.assertEqual(said[1][1:], ("dispatch", "closewindow", "address:0xab"))


class Windows(unittest.TestCase):
    def test_sway_names_only_windows_that_can_be_seen(self):
        tree = {
            "type": "root",
            "nodes": [
                {
                    "type": "output",
                    "nodes": [
                        {
                            "type": "workspace",
                            "name": "__i3_scratch",
                            "nodes": [],
                            "floating_nodes": [leaf(1, type="floating_con")],
                        },
                        {
                            "type": "workspace",
                            "name": "1",
                            "nodes": [leaf(2, visible=True), leaf(3, visible=False)],
                            "floating_nodes": [
                                leaf(4, visible=True, focused=True, type="floating_con")
                            ],
                        },
                    ],
                }
            ],
        }
        d = sway.Sway.__new__(sway.Sway)
        with mock.patch.object(sway, "said", return_value=tree):
            self.assertEqual([w["key"] for w in d.windows()], [4, 2])
            self.assertEqual(d.front()["title"], "w4")


@unittest.skipUnless(shutil.which("sh"), "needs sh")
class Install(unittest.TestCase):
    def sh(self, *a, **env):
        self.home = getattr(self, "home", None) or tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, True)
        base = {"PATH": "/usr/bin:/bin", "HOME": self.home, "XDG_RUNTIME_DIR": self.home}
        return subprocess.run(
            [str(ROOT / "install.sh"), *a],
            env={**base, **env},
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_says_plainly_what_it_cannot_do(self):
        for env, word in (
            (
                {
                    "XDG_CURRENT_DESKTOP": "KDE",
                    "KDE_SESSION_VERSION": "5",
                    "XDG_SESSION_TYPE": "wayland",
                },
                "Plasma 5",
            ),
            ({"XDG_CURRENT_DESKTOP": "XFCE", "WAYLAND_DISPLAY": "w"}, "X11 session"),
            ({}, "inside your desktop"),
        ):
            r = self.sh("--check", **env)
            self.assertEqual(r.returncode, 1)
            self.assertIn(word, r.stdout)
        self.assertEqual(os.listdir(self.home), [])

    def test_a_question_or_a_typing_mistake_installs_nothing(self):
        with tempfile.TemporaryDirectory() as home:
            for option, ends in (("--help", 0), ("-h", 0), ("--chekc", 2)):
                r = subprocess.run(
                    ["sh", str(ROOT / "install.sh"), option],
                    env={"PATH": os.environ["PATH"], "HOME": home},
                    capture_output=True,
                    text=True,
                )
                self.assertEqual((r.returncode, os.listdir(home)), (ends, []), option)
                self.assertIn("--remove", r.stdout)

    def test_each_desktop_gets_its_own_ending(self):
        """The whole installer in a home of its own. Downloads, systemd and the helper itself are
        stand-ins."""
        h = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, h, True)
        (h / "bin").mkdir()
        (h / "Desktop").mkdir()
        (h / "snap/chromium/common").mkdir(parents=True)
        code = h / "code"
        shutil.copytree(
            ROOT,
            code,
            ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", "build", ".gradle"),
        )
        (code / ".venv/bin").mkdir(parents=True)
        (code / "athena/desks/__main__.py").write_text(
            "import os, socket, sys\nif 'keys' in sys.argv: print('Super+G')\nelse: d = os.environ['XDG_RUNTIME_DIR'] + '/grab-throw'; os.makedirs(d, exist_ok=True); socket.socket(socket.AF_UNIX).bind(d + '/card.sock')\n"
        )
        for p, says in (
            (code / ".venv/bin/pip", ""),
            (code / ".venv/bin/python", ""),
            (h / "bin/gnome-shell", "echo GNOME Shell 46.0"),
            (h / "bin/systemctl", ""),
            (h / "bin/gsettings", ""),
            (h / "bin/gnome-extensions", ""),
        ):
            p.write_text("#!/bin/sh\n" + says + "\n")
            p.chmod(0o755)
        env = {
            "PATH": f"{h}/bin:/usr/bin:/bin",
            "HOME": str(h),
            "XDG_RUNTIME_DIR": str(h),
            "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nowhere",
        }
        for name, word, extension in (
            ("ubuntu:GNOME", "gnome-extensions enable", True),
            ("sway", ".config/sway/config", False),
        ):
            run = lambda *a: subprocess.run(
                [str(code / "install.sh"), *a],
                env={**env, "XDG_CURRENT_DESKTOP": name},
                capture_output=True,
                text=True,
                timeout=60,
            )
            if run("--check").stdout.count("Missing"):
                continue  # nothing is installed for a test
            shutil.rmtree(h / ".local", True)
            shutil.rmtree(h / "grab-throw", True)
            apps = h / ".local/share/applications"
            apps.mkdir(parents=True)
            entry = lambda where: f'[Desktop Entry]\nExec=/usr/bin/python3 "{where}/x.py"\n'
            for n in OLD:
                (apps / f"in.grabthrow.{n}.desktop").write_text(entry(code))
            (h / "Desktop/Athena Notes.desktop").write_text(entry(code))
            # carries our name, but starts something somewhere else
            (apps / "in.grabthrow.Find.desktop").write_text(entry("/elsewhere"))
            (apps / "other.desktop").write_text(entry(code))
            r = run()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn(word, r.stdout)
            self.assertEqual(
                (h / ".local/share/gnome-shell/extensions/grab-throw@local/card.js").exists(),
                extension,
            )
            # GNOME needs no helper
            self.assertEqual((h / "grab-throw/card.sock").exists(), not extension, name)
            helper = h / "snap/chromium/common/chromium/NativeMessagingHosts/in.grabthrow.host.py"
            self.assertTrue(helper.exists(), name)
            self.assertFalse((h / ".config/autostart").exists())
            self.assertEqual(os.listdir(h / "Desktop"), ["Athena.desktop"])
            left = ["in.grabthrow.Athena.desktop", "in.grabthrow.Find.desktop", "other.desktop"]
            self.assertEqual(sorted(os.listdir(apps)), left)
            self.entry(apps / left[0], code)
            said = subprocess.run(
                [str(h / ".local/bin/athena"), "--help"], env=env, capture_output=True, text=True
            )
            self.assertIn("athena scan", said.stdout, said.stderr)
            r = run("--remove")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(os.listdir(h / "Desktop"), [])
            self.assertEqual(sorted(os.listdir(apps)), left[1:])

    def entry(self, file, code):
        """Whole, found by everyday words, and everything it starts exists."""
        d = configparser.RawConfigParser(delimiters="=", interpolation=None)
        d.optionxform = str
        d.read(file)
        main = d["Desktop Entry"]
        self.assertEqual(main["Name"], "Athena")
        words = main["Keywords"].split(";")
        for w in ("scan", "qr", "connect", "notes", "check", "find", "mirror"):
            self.assertIn(w, words)
        acts = [a for a in main["Actions"].split(";") if a]
        self.assertEqual(["Desktop Entry", *(f"Desktop Action {a}" for a in acts)], d.sections())
        for s in d.sections():
            _, script, *word = shlex.split(d[s]["Exec"])
            self.assertEqual(script, f"{code}/athena")
            self.assertTrue(not word or word[0] in WORDS, word)

    def test_remove_knows_everything_the_installer_makes(self):
        gone = (ROOT / "athena/desks/remove.sh").read_text()
        for f in (ROOT / "shell-ext").glob("*.js"):
            with self.subTest(f.name):
                self.assertIn(f"$ext/{f.name}", gone)

    def test_remove_leaves_everything_of_yours(self):
        h = Path(tempfile.mkdtemp())
        self.home = str(h)
        ours = [
            ".local/share/gnome-shell/extensions/grab-throw@local/card.js",
            ".local/share/applications/in.grabthrow.Athena.desktop",
            ".local/share/applications/in.grabthrow.Book.desktop",
            ".config/autostart/in.grabthrow.Desk.desktop",
            ".config/grab-throw/folder",
            ".config/chromium/NativeMessagingHosts/in.grabthrow.host.json",
            "snap/chromium/common/chromium/NativeMessagingHosts/in.grabthrow.host.json",
            "snap/chromium/common/chromium/NativeMessagingHosts/in.grabthrow.host.py",
            ".local/bin/athena",
        ]
        yours = [
            ".local/share/gnome-shell/extensions/other@me/card.js",
            ".local/share/gnome-shell/extensions/grab-throw@local/mine.txt",
            ".config/grab-throw/config.json",
            ".cache/grab-throw/books/a.json",
            ".config/autostart/other.desktop",
            "Desktop/letter.txt",
            ".local/share/athena/recent.json",
        ]
        for f in ours + yours:
            (h / f).parent.mkdir(parents=True, exist_ok=True)
            mark = "# put here by the install.sh of Athena" if "bin" in f else ""
            (h / f).write_text(f'{mark}Exec=/usr/bin/python3 "{ROOT}/booklet.py"\n')
        # nothing here may reach the systemd or the desktop of the computer that runs the tests
        r = self.sh(
            "--remove", DBUS_SESSION_BUS_ADDRESS="unix:path=/nowhere", XDG_CURRENT_DESKTOP="none"
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([f for f in ours if (h / f).exists()], [])
        self.assertEqual([f for f in yours if not (h / f).exists()], [])
        # somebody else's program may have the same name
        (h / ".local/bin/athena").write_text("x")
        self.sh(
            "--remove", DBUS_SESSION_BUS_ADDRESS="unix:path=/nowhere", XDG_CURRENT_DESKTOP="none"
        )
        self.assertEqual((h / ".local/bin/athena").read_text(), "x")


@unittest.skipUnless(
    subprocess.run(
        [
            "/usr/bin/python3",
            "-c",
            "import gi, cairo; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk",
        ],
        capture_output=True,
    ).returncode
    == 0
    if Path("/usr/bin/python3").exists()
    else False,
    "needs GTK 3",
)
class Card(unittest.TestCase):
    """With the real drawing code, but without a screen: what is told to the desktop, and when."""

    def test_the_window_always_comes_back(self):
        r = subprocess.run(
            [
                "/usr/bin/python3",
                "-c",
                """
import sys, time; sys.path.insert(0, sys.argv[1])
from athena.desks import card
from athena.laptop import motion
told = []
class Desk:
    layered = False
    def see_through(self, w, on): told.append((w["key"], on))
    def close(self, w): told.append((w["key"], "close"))
    def windows(self): return []
    def find(self, key): return None
    def front(self): return None
c, me, other = card.Cards(Desk()), object(), object(); w = {"key": 7, "title": "Letter", "rect": (0, 0, 800, 600)}
def carry():
    c.do(me, {"do": "hello"}); c.m = motion.Motion((0, 0, 1280, 720), (0, 0, 800, 600), .5, 1, time.perf_counter()); c.mode = "carry"; c.target = c.real = w; c.vanish(w)
carry(); assert told == [(7, True)], told
assert not c.do(other, {"do": "close", "window": True}) and len(told) == 1   # only the one that carries it may close it
c.do(me, {"do": "left"}); assert c.mode == "back"; c.finish(); assert told[-1] == (7, False), told
told.clear(); carry(); c.do(me, {"do": "close", "window": True}); time.sleep(.3)
assert (7, "close") in told and (7, True) == told[0], told
told.clear(); carry(); c.do(me, {"do": "gone"}); assert told == [(7, True), (7, False)], told
told.clear(); carry(); t = time.perf_counter()
def wait(secs):   # as the screen's clock would do it
    global t
    for _ in range(int(secs * 100)): t += .01; c.m.step(t)
wait(.5); assert c.do(me, {"do": "rest", "side": "right"}) and not c.do(me, {"do": "rest", "side": "right"})   # asked once
wait(.1); assert c.m.x < 1100, "it drifts, it doesn't jump"
wait(2); wide = c.m.size[0] * c.m.scale; assert 1280 - wide / 2 < c.m.x - wide / 2 < 1280 < c.m.x + wide / 2, "a strip stays in sight"
c.do(me, {"do": "move", "x": .5, "y": .5}); wait(.5); assert c.mode == "carry" and abs(c.m.x - 640) < 5, "the hand has it back"
c.do(me, {"do": "rest", "side": "left"}); c.do(me, {"do": "off", "side": "right"}); assert c.m.goal[0] < 0, "it goes on where it was"
assert c.do(me, {"do": "busy"}); c.do(me, {"do": "gone"}); assert not c.waits
""",
                str(ROOT),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(r.returncode, 0, r.stderr)


class Heal(unittest.TestCase):
    def test_starts_the_helper_again_outside_gnome(self):
        from athena import heal

        with (
            mock.patch.dict(os.environ, XDG_CURRENT_DESKTOP="XFCE"),
            mock.patch.object(heal, "alive", side_effect=[False, True]),
            mock.patch.object(heal.subprocess, "Popen") as start,
        ):
            self.assertEqual(heal.windows()[0], heal.FIXED)
        self.assertTrue(Path(start.call_args.args[0][1]).is_dir())


if __name__ == "__main__":
    unittest.main()
