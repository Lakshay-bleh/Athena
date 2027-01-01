"""This keyboard on the phone and its screen here, on the desktops besides GNOME, Windows and the
Mac: as far as it goes without a window. The line itself is in test_keys.py."""

import json, os, queue, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
from athena import keyed, locked


class Keyed(unittest.TestCase):
    def setUp(self):
        self.said, self.left = [], []
        self.k = keyed.Keyed(self.said.append, lambda: self.left.append(1), (100, 50, 200, 400))

    def test_what_goes_over(self):
        for a in (
            ("a", "a"),
            ("Return", "\r"),
            ("Prior", ""),
            ("c", "\x03", True),
            ("q", "\x11", True),
            ("Shift_L", ""),
            ("Tab", "\t", False, True),
            ("eacute", "é"),
        ):
            self.k.key(*a)
        self.assertEqual(
            self.said,
            [{"text": "a"}, {"key": "Return"}, {"key": "Page_Up"}, {"edit": "copy"}, {"text": "é"}],
        )

    def test_the_pointer(self):
        self.k.move(200, 250)
        self.k.move(0, 9999)
        self.k.button(1, True, 100, 50)
        self.k.button(1, False, 300, 450)
        self.k.button(3, True, 0, 0)
        self.k.button(3, False, 0, 0)
        self.k.button(2, True, 0, 0)
        self.k.wheel(200, 250, 0, 1)
        self.k.wheel(1, 1, 0, 0)
        self.assertEqual(
            self.said,
            [
                {"m": [0.5, 0.5]},
                {"m": [0, 1]},
                {"down": [0, 0]},
                {"up": [1, 1]},
                {"do": "back"},
                {"do": "home"},
                {"scroll": [0.5, 0.5, 0, 1]},
            ],
        )

    def test_escape(self):
        t = [10.0]
        with mock.patch.object(keyed.time, "monotonic", lambda: t[0]):
            self.k.key("Escape")
            t[0] += 0.2
            self.assertFalse(self.k.tick())
            self.k.up("Escape")
            self.assertEqual((self.said, self.left), ([{"do": "back"}], []))
            self.k.key("Escape")
            t[0] += 0.5
            self.k.key("Escape")
            t[0] += 0.3
            self.assertTrue(self.k.tick())
            self.assertEqual((len(self.said), self.left), (1, [1]))  # it repeats while it is held


class Locked(unittest.TestCase):
    def test_who_is_asked(self):
        for answers, want in (
            ({}, False),
            ({"loginctl": "yes"}, True),
            ({"loginctl": "no", "gdbus": "(true,)"}, True),
            ({"gdbus": "(false,)"}, False),
            ({"pgrep": "812"}, True),
        ):
            with mock.patch.object(locked, "said", lambda *a: answers.get(a[0], "")):
                self.assertEqual(locked.linux(), want, answers)

    def test_when_nobody_can_say(self):
        with (
            mock.patch.object(locked, "linux", side_effect=OSError),
            mock.patch.dict(os.environ, {"ATHENA_SYSTEM": ""}),
            mock.patch.object(locked.sys, "stderr"),
        ):
            self.assertFalse(locked.now())

    def test_it_ends_when_locked(self):
        is_, over = [False], threading.Event()
        with mock.patch.object(locked, "now", lambda: is_[0]):
            locked.watch(over.set, every=0.02)
            self.assertFalse(over.wait(0.1))
            is_[0] = True
            self.assertTrue(over.wait(2))


# Windows and the Mac share these; one of the two has to be chosen before they are read, so they run
# in a program of their own.
OTHER = """
import json, os, sys, threading, time, queue
from unittest import mock
for n in ("objc", "AppKit", "Foundation", "Quartz", "ApplicationServices", "AVFoundation", "PyObjCTools"): sys.modules[n] = mock.MagicMock()
sys.modules["Foundation"].NSObject = object
sys.modules["tkinter"] = tk = mock.MagicMock(); tk.Tk = object; sys.modules["tkinter.font"] = tk.font   # no window here
from athena.laptop import fit
from athena.laptop import phones, keys as window, mirror
from athena import door, keys, locked
"""


@unittest.skipIf(sys.platform == "win32", "needs small programs with #!")
class Other(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = Path(d.name)
        (self.d / "bin").mkdir()

    def run_(self, code):
        r = subprocess.run(
            [sys.executable, "-c", OTHER + code],
            cwd=HERE,
            text=True,
            capture_output=True,
            timeout=60,
            env={
                "PATH": str(self.d / "bin"),
                "HOME": str(self.d),
                "ATHENA_HOME": str(self.d),
                "ATHENA_SYSTEM": "mac",
                "LANG": "C.UTF-8",
                "PYTHONPATH": str(HERE),
            },
        )
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_the_line_to_the_phone(self):
        said, heard = self.run_("""
from tests.test_keys import Phone
p = Phone(bytes.fromhex(phones.door_note()["key"]), {"t": "keys", "ok": True, "w": 1080, "h": 2400})
phones.store({"id": "ab" * 8, "name": "Pixel", "host": "127.0.0.1", "line": p.port})
w = object.__new__(window.Window); w.lines, w.said = queue.Queue(), queue.Queue()
t = threading.Thread(target=w.run, daemon=True); t.start(); on = w.said.get(timeout=9)
w.lines.put({"text": "hi"}); first = p.heard.get(timeout=5); w.lines.put(None); last = p.heard.get(timeout=5); t.join(5)
print(json.dumps([[on["t"], on["ratio"], w.said.get(timeout=5)["text"]], [first, last]]))
""")
        self.assertEqual((said, heard), (["on", 0.45, ""], [{"text": "hi"}, {"do": "over"}]))

    def program(self, name, does):
        f = self.d / "bin" / name
        f.write_text("#!/bin/sh\n" + does + "\n")
        f.chmod(0o755)

    def test_the_screen_here(self):
        """Only the paired phone's own address counts, and what isn't there is said."""
        self.assertIn(
            "needs scrcpy",
            self.run_(
                'mirror.PLACES = (); phones.address = lambda: "192.168.1.7"; said = []; mirror.Mirror(said.append).toggle(); print(json.dumps(said[0]))'
            ),
        )
        self.program("scrcpy", 'echo "$@" >> "$HOME/shown"; exec /usr/bin/sleep 20')
        self.program(
            "adb",
            'echo "$@" >> "$HOME/adb"; case "$1" in devices) echo "192.168.1.9:555 device"; [ -f "$HOME/on" ] && echo "192.168.1.7:4444 device";; mdns) echo "adb-x _adb-tls-connect._tcp 192.168.1.7:4444"; echo "adb-y _adb-tls-connect._tcp 192.168.1.9:1";; connect) echo > "$HOME/on";; esac; exit 0',
        )
        got = self.run_("""
phones.address = lambda: "192.168.1.7"; is_ = [False]; locked.now = lambda: is_[0]; said = []; m = mirror.Mirror(said.append); out = []
def up(yes):
    end = time.time() + 8
    while time.time() < end and bool(m.p) != yes: time.sleep(.02)
    time.sleep(.3); out.append(bool(m.p))
go = lambda: threading.Thread(target=m.toggle, daemon=True).start()
go(); up(True); go(); up(False)
go(); up(True); is_[0] = True; up(False); go(); time.sleep(.5); out.append(bool(m.p))
print(json.dumps([out, said]))
""")
        self.assertEqual(got, [[True, False, True, False, False], []])
        shown = (self.d / "shown").read_text().splitlines()
        self.assertEqual(len(shown), 2)
        self.assertTrue(
            all(l.startswith("-s 192.168.1.7:4444 ") and "--no-power-on" in l for l in shown)
        )
        self.assertEqual((self.d / "adb").read_text().count("connect 192"), 1)


if __name__ == "__main__":
    unittest.main()
