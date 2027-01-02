"""Connect a device on Windows and the Mac. The system itself is a stand-in; the codes, the lines
and the files are the real ones, in a folder of their own.
It comes after test_mac: that one chooses the system before anything of laptop/ is read."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from athena import ROOT, asone, door, mates, meet, others
from athena.laptop import connect, phones, pretend
from tests import test_meet

# What lies on a Windows computer or a Mac with Athena 0.3.0: a phone and a computer, as the version
# before this one wrote them, letter for letter
DOOR = '{"key": "' + "ab" * 32 + '", "port": 41234, "post": true}'
PEER = (
    '{"id": "a1a1a1a1a1a1a1a1", "name": "Galaxy S26", "host": "192.168.1.7", "line": 40123, "key": "'
    + "cd" * 32
    + '", "way": "door"}'
)
ME = "0123456789abcdef"
COMPUTERS = (
    '{"all": [{"id": "c3c3c3c3c3c3c3c3", "name": "Shelf", "host": "10.0.0.9", "port": 5001, "key": "'
    + "ef" * 32
    + '", "free": true, "local": "shelf.local"}]}'
)
CONFIG = '{\n "shortcut": "Ctrl+Alt+H",\n "camera": "1"\n}'
TODAY = {
    "door.json": DOOR,
    "peer.json": PEER,
    "me": ME,
    "computers.json": COMPUTERS,
    "config.json": CONFIG,
}


def until(what, wait=6):
    end = time.time() + wait
    while time.time() < end:
        if got := what():
            return got
        time.sleep(0.01)
    raise AssertionError("it never came")


class Files:
    """What fit.py puts in its place, and a folder for it."""

    def place(self):
        for o, k, v in (
            (others, "first", phones.First()),
            (phones, "PEER", self.dir / "peer.json"),
            (mates, "opened", lambda: phones.door_note()["port"]),
            (mates, "ALONE", True),  # 127.0.0.1 is a home here
        ):
            p = mock.patch.object(o, k, v)
            p.start()
            self.addCleanup(p.stop)

    def today(self):
        for name, text in TODAY.items():
            (self.dir / name).write_text(text)

    def files(self):
        return {n: (self.dir / n).read_text() for n in TODAY}


class Shared(Files, test_meet.Whole):
    """Everything test_meet asks of Linux, asked of what Windows and the Mac do."""

    def setUp(self):
        super().setUp()
        self.place()

    def test_known_from_a_throw(self):
        self.today()
        a, e = meet.greet(
            self.asks("f1" * 8, again=test_meet.again("ab" * 32, b"s" * 32)), b"s" * 32, "10.0.0.2"
        )
        self.assertEqual((e["t"], e.get("now"), a["door"]["key"]), ("met", None, "ab" * 32))

    def test_what_an_older_athena_wrote_goes_on(self):
        """Nothing is asked after an update and no file changes. A second phone comes beside the
        first, and the first one may scan again and keeps its key."""
        self.today()
        self.assertEqual(
            [(x["name"], x["kind"], x.get("throws")) for x in meet.known()["all"]],
            [("Galaxy S26", "phone", True), ("Shelf", "computer", None)],
        )
        now = others.main()
        self.assertEqual(
            (now["key"], now["at"], now["line"], now["friend"]),
            ("ab" * 32, "192.168.1.7", 40123, "cd" * 32),
        )
        self.assertTrue(mates.all_()[0]["free"])
        self.assertEqual(others.first.me(), ME)
        self.assertEqual(self.files(), TODAY)
        self.assertEqual(self.second()[1]["now"], "Galaxy S26")
        self.assertEqual(self.files(), TODAY)
        a, e = meet.greet(self.asks(name="Galaxy S26"), b"t" * 32, "192.168.1.9")
        self.assertEqual((a["door"]["key"], a["door"]["port"]), ("ab" * 32, 41234))
        self.assertEqual((phones.load()["host"], e.get("now")), ("192.168.1.9", None))

    def test_there_and_back_with_todays_files(self):
        self.today()
        self.second()
        self.assertTrue(others.use("b2" * 8))
        self.assertEqual((phones.load()["name"], phones.address()), ("Nokia", "192.168.1.8"))
        self.assertTrue(others.use("a1" * 8))
        self.assertEqual(json.loads((self.dir / "peer.json").read_text()), json.loads(PEER))
        self.assertEqual(phones.door_note()["key"], "ab" * 32)
        self.assertEqual(self.config()["shortcut"], "Ctrl+Alt+H")

    def test_who_is_there(self):
        """Also an old app, which knows only the key it made out of the code."""
        here = pretend.Phone("Pixel", old=True)
        here.friend = bytes.fromhex("cd" * 32)
        self.today()
        phones.met(host="127.0.0.1", line=here.port)
        others.keep({"id": "b2" * 8, "name": "Nokia", "key": "cd" * 32, "line": 1, "at": "127.0.0.1"})
        mates.forget("c3" * 8)
        with mock.patch.object(pretend.Wire, "hear", self.awake(pretend.Wire.hear)):
            self.assertEqual(meet.states(), {"a1" * 8: True, "b2" * 8: False})

    def awake(self, hear):
        """The stand-in knows only health; an app says more."""

        def heard(wire):
            m = hear(wire)
            if m.get("ask") == "awake":
                wire.send({"t": "awake", "ok": True})
                raise OSError("said")
            return m

        return heard

    def test_another_phone_at_the_door_is_not_taken_for_the_first(self):
        self.today()
        key = self.second()[0]["door"]["key"]
        srv = door.socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)

        def knocks(key):
            t = threading.Thread(
                target=lambda: self.quiet(
                    door.visit, srv.accept()[0], bytes.fromhex("ab" * 32), lambda *a: 1
                )
            )
            t.start()
            m = {"host": "127.0.0.1", "port": srv.getsockname()[1], "key": key, "name": "", "id": ""}
            s, w = mates.dial(m)
            with s:
                w.say(t="sheet", book="b", page=1)
                w.send(b"jpeg", 1)
                self.assertEqual(w.hear()["t"], "kept")
            t.join(3)

        knocks(key)
        self.assertEqual(phones.address(), "192.168.1.7")
        self.assertEqual(others.get("b2" * 8)["at"], "127.0.0.1")
        knocks("ab" * 32)
        self.assertEqual(phones.address(), "127.0.0.1")

    def test_chosen_while_it_was_called(self):
        """A call takes seconds. What it found out about one phone is not written to another."""
        self.today()
        self.second()

        def ask(way):
            others.use("b2" * 8)
            return {"ask": "health"}

        phone = pretend.Phone()
        phone.key = bytes.fromhex("ab" * 32)
        phones.met(host="127.0.0.1", line=phone.port)
        self.assertEqual(phones.call(ask)[1], "door")
        self.assertEqual((phones.load()["id"], phones.load()["host"]), ("b2" * 8, "192.168.1.8"))


class Page(Files, test_meet.Folder):
    """The page without its window."""

    def setUp(self):
        super().setUp()
        self.place()
        self.changes, self.codes = [], []
        real = meet.code
        p = mock.patch.object(
            meet, "code", lambda *a: self.codes.append(real(*a)) or self.codes[-1]
        )
        p.start()
        self.addCleanup(p.stop)

    phone = test_meet.Whole.phone

    def page(self, **more):
        c = connect.Connect(
            lambda: self.changes.append(1), "Ctrl+Alt+G", lambda: ["127.0.0.1"], **more
        )
        c.begin()
        self.addCleanup(c.shut)
        self.new(c, "code")
        return c

    def new(self, c, what):
        until(lambda: what in c.step())

    def test_shows_a_code_and_the_phone_scans_it(self):
        c = self.page()
        self.assertRegex(c.letters, "^([0-9A-Z]{4}-){5}[0-9A-Z]{4}$")
        self.assertEqual(c.picture[:4], b"\x89PNG")
        a, b = pretend.Phone("Pixel"), pretend.Phone("Nokia")
        self.assertTrue(a.scan(self.codes[-1]))
        self.new(c, "done")
        self.assertIn("press Ctrl+Alt+G and throw", c.says)
        until(lambda: len(self.codes) > 1)  # each is good for one
        self.assertTrue(b.scan(self.codes[-1]))
        self.new(c, "done")
        self.assertIn("Throws still go to Pixel", c.says)
        until(lambda: c.step() is not None and len(c.rows()) == 2)
        self.assertTrue(c.limit())

        # a throw calls the one that is chosen, and only that one
        call = "GT1 127.0.0.1 9 " + "A" * 43 + "="
        self.assertEqual(phones.ring("", call, lambda: None), "up")
        self.assertEqual((len(a.throws), len(b.throws)), (1, 0))
        before = len(self.changes)
        c.use(b.id)
        until(lambda: c.step() is not None and c.rows()[0]["name"] == "Nokia")
        self.assertGreater(len(self.changes), before)  # the waiting throw is made new
        self.assertEqual(phones.ring("", call, lambda: None), "up")
        self.assertEqual((len(a.throws), len(b.throws)), (1, 1))

        c.remove(b.id)  # the other one takes its place
        until(lambda: c.step() is not None and [r["name"] for r in c.rows()] == ["Pixel"])
        self.assertEqual(phones.ring("", call, lambda: None), "up")
        self.assertEqual((len(a.throws), len(b.throws)), (2, 1))
        c.remove(a.id)
        until(lambda: c.step() is not None and not c.rows())
        self.assertFalse((self.dir / "peer.json").exists())
        self.assertNotIn(phones.door_note()["key"], (a.key.hex(), b.key.hex()))

    def test_types_the_letters_of_a_phone(self):
        c = self.page()
        text, got = self.phone(typed=True)
        c.join("-".join(text[i : i + 4] for i in range(0, 24, 4)).lower())
        self.assertTrue(c.busy)
        self.new(c, "done")
        self.assertEqual((phones.load()["name"], phones.load()["line"]), ("S26", 40555))
        self.assertEqual(got["said"]["door"]["key"], phones.door_note()["key"])
        self.assertEqual(c.busy, False)
        c.join("not a code")
        until(lambda: c.step() and not c.busy)
        self.assertIn("isn't the whole code", c.says)

    def test_the_camera_gives_nothing(self):
        """Then typing is what is left, and it says so."""
        from athena import lens, own
        from athena.laptop import camera

        class Cap:
            isOpened = lambda self: False
            read = lambda self: (False, None)
            release = lambda self: None

        self.conf.write_text('{"camera": "2"}')
        was = own.CAMERA
        self.addCleanup(setattr, own, "CAMERA", was)
        with mock.patch.object(camera, "open", lambda: lens.Straight(Cap())):
            c = self.page()
            c.look()
            self.assertTrue(c.looking)
            until(lambda: c.step() is not None and not c.looking)
        self.assertEqual(own.CAMERA, "2")  # the one chosen in the settings
        self.assertIn("Type the letters", c.says)

    def test_a_code_ends_with_its_page(self):
        c = self.page()
        c.shut()
        until(lambda: not self.takes(self.codes[-1]))

    def takes(self, text):
        try:
            door.socket.create_connection(("127.0.0.1", int(text.split(" ")[2])), 1).close()
            return True
        except OSError:
            return False

    def test_only_from_home(self):
        c = self.page()
        with mock.patch.object(phones, "home", lambda ip: False):
            d = connect.Connect(where=lambda: ["127.0.0.1"])
            d.begin()
            self.addCleanup(d.shut)
            self.new(d, "code")
            with self.assertRaises(OSError):
                pretend.Phone().scan(self.codes[-1])
        self.assertIsNone(others.main())
        self.assertEqual(c.rows(), [])

    def test_no_wifi(self):
        at = []
        c = connect.Connect(where=lambda: at)
        c.begin()
        self.addCleanup(c.shut)
        self.new(c, "code")
        self.assertEqual((c.says, c.picture, c.letters), (connect.NO_WIFI, None, ""))
        at.append("127.0.0.1")
        self.new(c, "code")
        self.assertEqual(c.says, connect.HELLO)
        self.assertTrue(c.letters)


# One of the two systems has to be chosen before anything is read, so these are programs of their own
SYSTEM = """
import json, os, sys
from unittest import mock
from athena.laptop import stage
stage.put_up()
from athena.laptop import fit, bar, phones, tray
from athena import asone, door, mates, meet, others, own
"""
MENU = {
    "windows": """
t = object.__new__(bar.Tray); t.settings, t.window, t.opened = {}, 1, []
t.open = lambda *a: t.opened.append(list(a))
items = []
bar.add_item = lambda m, how, n, text: items.append((n, text))
bar.track = lambda *a: next(n for n, text in items if text == "Connect a device")
t.menu()
print(json.dumps([[t for _, t in items], t.opened]))
""",
    "mac": """
t = object.__new__(bar.Tray); t.settings, t.opened = {}, []
t.open = lambda *a: t.opened.append(list(a))
made = []
bar.NSMenuItem.alloc.return_value.initWithTitle_action_keyEquivalent_ = lambda *a: made.append(a) or mock.MagicMock()
bar.Ear.alloc = classmethod(lambda c: mock.Mock(init=lambda: c()))
bar.HotKeys = mock.Mock()
with mock.patch.object(bar, "AppHelper"): t.run(True)
do = next(a[1] for a in made if a[0] == "Connect a device")
getattr(t.ear, do.replace(":", "_"))(None)
print(json.dumps([[a[0] for a in made], t.opened]))
""",
}


@unittest.skipIf(sys.platform == "win32", "stands in for it")
class Systems(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name)
        self.conf = self.home / ".config/grab-throw"
        self.conf.mkdir(parents=True)

    def run_(self, system, code):
        r = subprocess.run(
            [sys.executable, "-c", SYSTEM + code],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
            env={
                "HOME": str(self.home),
                "ATHENA_HOME": str(self.home),
                "ATHENA_SYSTEM": system,
                "PATH": "/usr/bin:/bin",
                "LANG": "C.UTF-8",
                "PYTHONPATH": str(ROOT),
            },
        )
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_an_update_keeps_what_was_connected(self):
        """The whole program starts with the files of today, and throws to the same phone."""
        for n, text in TODAY.items():
            (self.conf / n).write_text(text)
        for system in ("windows", "mac"):
            with self.subTest(system):
                all_, name, key, port, me, catches, line = self.run_(
                    system,
                    """
from athena import post
print(json.dumps([meet.known()["all"], own.NAMES["phone"], others.main()["key"], mates.opened(), others.first.me(), mates.phone_there(), post.port()]))
""",
                )
                self.assertEqual([x["name"] for x in all_], ["Galaxy S26", "Shelf"])
                self.assertEqual((name, key, port), ("Galaxy S26", "ab" * 32, 41234))
                self.assertEqual((me, catches, line), (ME, True, 40123))
                self.assertEqual({n: (self.conf / n).read_text() for n in TODAY}, TODAY)

    def test_the_menu_opens_it(self):
        for system, code in MENU.items():
            with self.subTest(system):
                items, opened = self.run_(system, code)
                self.assertIn("Connect a device", items)
                self.assertEqual(opened, [["panel", "connect"]])


if __name__ == "__main__":
    unittest.main()
