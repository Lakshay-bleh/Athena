import json, os, socket, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
from athena import asone, door


class Near(unittest.TestCase):
    """The laptop's side, with a door of its own and no real phone, speaker or message."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        note = self.dir / "door.json"
        note.write_text(json.dumps({"key": "ab" * 32, "port": 1}))
        for o, k, v in (
            (door, "NOTE", note),
            (door, "LINE", self.dir / "line"),
            (door, "RUN", self.dir),
            (asone, "AT", self.dir / "at"),
        ):
            p = mock.patch.object(o, k, v)
            p.start()
            self.addCleanup(p.stop)

    def knock(self, question, key="ab" * 32):
        """What the phone does at the door."""
        import hashlib, hmac, struct
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        a, b = socket.socketpair()
        a.settimeout(5)
        t = threading.Thread(target=lambda: self.visit(b), daemon=True)
        t.start()
        theirs, mine = door.exact(a, 16), os.urandom(16)
        box = AESGCM(
            hmac.new(bytes.fromhex(key), b"athena door" + theirs + mine, hashlib.sha256).digest()
        )
        c = box.encrypt(struct.pack(">IQ", 1, 0), b"\0" + json.dumps(question).encode(), None)
        a.sendall(mine + struct.pack(">I", len(c)) + c)
        try:
            (n,) = struct.unpack(">I", door.exact(a, 4))
            return json.loads(box.decrypt(struct.pack(">IQ", 0, 0), door.exact(a, n), None)[1:])
        finally:
            a.close()
            t.join(5)

    def visit(self, c):
        try:
            door.visit(c, bytes.fromhex("ab" * 32), None)
        except Exception:
            pass


class Finding(Near):
    def phone(self, answer, late=0):
        """A phone on the other end of the line, as Line.java answers."""
        import hashlib, hmac, struct
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        srv = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)
        door.LINE.write_text(str(srv.getsockname()[1]))
        heard = []

        def serve():
            for n in range(3):
                try:
                    c, _ = srv.accept()
                except OSError:
                    return
                with c:
                    if n < late:
                        continue
                    mine = os.urandom(16)
                    c.sendall(mine)
                    theirs = door.exact(c, 16)
                    box = AESGCM(
                        hmac.new(
                            bytes.fromhex("ab" * 32), b"athena line" + mine + theirs, hashlib.sha256
                        ).digest()
                    )
                    (size,) = struct.unpack(">I", door.exact(c, 4))
                    heard.append(
                        json.loads(
                            box.decrypt(struct.pack(">IQ", 0, 0), door.exact(c, size), None)[1:]
                        )
                    )
                    a = box.encrypt(
                        struct.pack(">IQ", 1, 0), b"\0" + json.dumps(answer).encode(), None
                    )
                    c.sendall(struct.pack(">I", len(a)) + a)

        threading.Thread(target=serve, daemon=True).start()
        return heard

    def test_the_phone_rings(self):
        """Also when its Wi-Fi naps at first, and at the address it last came from."""
        heard, said = self.phone({"t": "ringing"}, late=2), []
        asone.here("127.0.0.1")
        with (
            mock.patch.object(asone.phone, "address", lambda: None),
            mock.patch.object(asone, "say", lambda text, *b, **k: said.append(text) or "Stop"),
        ):
            self.assertEqual(asone.ask({"ask": "ring"}, 5), {"t": "ringing"})
        self.assertEqual(heard, [{"ask": "ring"}])

    def test_what_it_says(self):
        for answer, words, code in (
            (None, "didn't answer", 1),
            ({"t": "talking"}, "in a call", 1),
            ({"t": "?"}, "Update", 1),
            ({"t": "ringing"}, "Touch it", 0),
        ):
            asked, said = [], []
            with (
                mock.patch.object(asone, "ask", lambda q, *a: asked.append(q["ask"]) or answer),
                mock.patch.object(asone, "say", lambda text, *b, **k: said.append(text) or "Stop"),
            ):
                self.assertEqual(asone.find(), code)
            self.assertIn(words, said[0])
            self.assertEqual(asked, ["ring", "hush"] if code == 0 else ["ring"])

    def test_nobody_there(self):
        with mock.patch.object(asone.phone, "address", lambda: None):
            self.assertIsNone(asone.ask({"ask": "ring"}, 0))


class Ringing(Near):
    SINKS = [
        {
            "name": "bluez_output.1",
            "ports": [{"name": "headset-speaker"}],
            "volume": {"mono": {"value": 9}},
        },
        {
            "name": "alsa_output.pci",
            "ports": [{"name": "[Out] Speaker"}, {"name": "[Out] Headphones"}],
            "active_port": "[Out] Headphones",
            "mute": True,
            "volume": {"front-left": {"value": 13107}, "front-right": {"value": 13100}},
        },
    ]

    def setUp(self):
        """Small programs stand in for the real ones, so nothing is heard."""
        super().setUp()
        bin_ = self.dir / "bin"
        bin_.mkdir()
        self.did = self.dir / "did"
        for name, body in (
            ("pactl", f'[ "$1" = -f ] && exec cat {self.dir}/sinks; echo "$@" >> {self.did}'),
            ("pw-play", f'echo "play $2" >> {self.did}; exec sleep 1'),
            ("gdbus", f'echo "(uint64 $(cat {self.dir}/idle),)"'),
        ):
            f = bin_ / name
            f.write_text(f"#!/bin/sh\n{body}\n")
            f.chmod(0o755)
        (self.dir / "sinks").write_text(json.dumps(self.SINKS))
        (self.dir / "idle").write_text("900000")
        p = mock.patch.dict(
            os.environ, {"PATH": f"{bin_}:{os.environ['PATH']}", "XDG_RUNTIME_DIR": str(self.dir)}
        )
        p.start()
        self.addCleanup(p.stop)
        (self.dir / "grab-throw").mkdir()
        mock.patch.object(
            door, "RUN", self.dir / "grab-throw"
        ).start()  # taken back with the one above

    def until(self, what, patience=8):
        end = time.time() + patience
        while time.time() < end:
            if what():
                return True
            time.sleep(0.05)
        return False

    AFTER = [
        "set-sink-volume alsa_output.pci 13107",
        "set-sink-mute alsa_output.pci 1",
        "set-sink-port alsa_output.pci [Out] Headphones",
    ]

    def test_rings_until_touched(self):
        """Loud on its own speaker, though the sound was off and went to the headphones; afterwards
        all as it was."""
        self.assertTrue(self.knock({"t": "ring"})["ringing"])
        self.assertTrue(self.until(lambda: self.did.exists() and "play" in self.did.read_text()))
        self.assertTrue(self.until(asone.ringing))
        (self.dir / "idle").write_text("20")
        self.assertTrue(self.until(lambda: not asone.ringing()))
        did = self.did.read_text().splitlines()
        self.assertEqual(
            did[:4],
            [
                "set-sink-port alsa_output.pci [Out] Speaker",
                "set-sink-mute alsa_output.pci 0",
                "set-sink-volume alsa_output.pci 100%",
                "play alsa_output.pci",
            ],
        )
        self.assertEqual(did[-3:], self.AFTER)

    def test_the_phone_ends_it(self):
        self.knock({"t": "ring"})
        self.assertTrue(self.until(asone.ringing))
        self.assertTrue(self.until(lambda: self.did.exists() and "play" in self.did.read_text()))
        self.assertFalse(self.knock({"t": "hush"})["ringing"])
        self.assertTrue(self.until(lambda: not asone.ringing()))
        self.assertEqual(self.did.read_text().splitlines()[-3:], self.AFTER)
        self.assertTrue(self.knock({"t": "hush"})["ok"])  # said twice

    def test_a_stranger_hears_nothing(self):
        with self.assertRaises(OSError):
            self.knock({"t": "ring"}, key="cd" * 32)
        self.assertIsNone(asone.ringing())


class Several(unittest.TestCase):
    """Many files in one throw, both ways."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.trip = self.dir / "Trip"
        (self.trip / "Day 1").mkdir(parents=True)
        for f, b in (
            ("plan.txt", b"plan"),
            ("Day 1/sea.jpg", b"x" * 600_000),
            ("Day 1/empty.txt", b""),
        ):
            (self.trip / f).write_bytes(b)

    def test_what_goes(self):
        from athena import bundle

        one = str(self.trip / "plan.txt")
        t = str(self.trip)
        self.assertEqual(bundle.spread([one]), ("", [(one, "")]))
        self.assertEqual(
            bundle.spread([t]),
            (
                "Trip",
                [(one, ""), (t + "/Day 1/empty.txt", "Day 1"), (t + "/Day 1/sea.jpg", "Day 1")],
            ),
        )
        label, all_ = bundle.spread([one, t], 1767052800)
        self.assertTrue(label.startswith("2 files "))
        self.assertEqual({p for _, p in all_}, {"", "Trip", "Trip/Day 1"})

    def test_better_zipped(self):
        """Nothing that would get lost on the way: hidden files, links, empty folders, or far too
        many."""
        from athena import bundle

        for make in (
            lambda d: (d / ".git").mkdir(),
            lambda d: (d / "l").symlink_to(d / "plan.txt"),
            lambda d: (d / "none").mkdir(),
            lambda d: [(d / f"{n}.txt").touch() for n in range(301)],
        ):
            with tempfile.TemporaryDirectory(dir=self.dir) as d:
                make(Path(d))
                self.assertIsNone(bundle.spread([d]))

    def test_to_the_phone(self):
        """A phone that can takes the folder as it is; an older one still gets a zip."""
        from athena import carry, pick

        for many, names in (
            (True, [("plan.txt", None), ("empty.txt", "Day 1"), ("sea.jpg", "Day 1")]),
            (False, [("Trip.zip", None)]),
        ):
            p = carry.Phone.__new__(carry.Phone)
            out = []
            p.conn, p.state, p.over, p.many, p.picture, p.uploaded, p.events = (
                object(),
                "ready",
                False,
                many,
                None,
                None,
                __import__("queue").Queue(),
            )
            p.item = pick.file_item("open folder", [str(self.trip)])
            p._send = lambda kind, body: out.append((kind, body))
            with mock.patch.object(pick, "ZIPS", self.dir / "zips"):
                p._upload()
            said = [json.loads(b) for k, b in out if k == carry.JSON]
            self.assertIsNone(p.event())
            self.assertEqual([(m["name"], m.get("in")) for m in said if m["t"] == "file"], names)
            self.assertEqual(said[0].get("folder"), "Trip" if many else None)
            self.assertEqual(said[0]["size"], sum(len(b) for k, b in out if k == carry.DATA))

    FILES = [
        {"name": "a.txt", "size": 3},
        {"name": "../b.txt", "size": 2, "in": "../In/.."},
        {"name": "none.txt", "size": 0},
    ]

    def bundle(self, folder="Trip"):
        from athena import bundle

        return bundle.Bundle(self.FILES, folder, self.dir / "box")

    def fill(self, b):
        b.add(b"ab")
        b.add(b"c")
        b.end()
        b.add(b"de")
        b.end()
        b.end()

    def test_from_the_phone(self):
        """All in one new folder, none of them outside it, and nothing half beside it."""
        for want in ("Trip", "Trip (2)"):
            b = self.bundle()
            self.fill(b)
            self.assertTrue(b.wait())
            to = Path(b.keep())
            self.assertEqual(to, self.dir / "box" / want)
            self.assertEqual(
                {str(f.relative_to(to)): f.read_bytes() for f in to.rglob("*") if f.is_file()},
                {
                    "a.txt": b"abc",
                    "From the phone/In/From the phone/_b.txt": b"de",
                    "none.txt": b"",
                },
            )
        self.assertEqual(sorted(p.name for p in (self.dir / "box").iterdir()), ["Trip", "Trip (2)"])
        from athena import parcel

        self.assertEqual(parcel.order(str(to)), ["xdg-open", str(to)])

    def test_cut_off(self):
        for end in (lambda b: b.lose(), lambda b: b.end(), lambda b: (b.add(b"abcd"), b.end())):
            b = self.bundle()
            b.add(b"a")
            end(b)
            self.assertFalse(b.wait())
            self.assertEqual(list((self.dir / "box").iterdir()), [])


class Undoing(Near):
    """What is needed to bring a throw back. The desktop's half is tried in a desktop of its own."""

    def going(self, closing="window", look="window", **ctx):
        g = mock.Mock(spec=["ctx", "closing", "look"])
        g.ctx, g.closing, g.look = (
            {"wm_class": "org.gnome.Evince", "app_id": "org.gnome.Evince.desktop", **ctx},
            closing,
            look,
        )
        return g

    def test_what_left(self):
        from athena import undo

        page = {
            "kind": "tab",
            "send": "link",
            "value": "https://a.example/x",
            "tab": {"sock": "s", "id": 3},
        }
        self.assertEqual(
            undo.sent(page, self.going("tab", "item", wm_class="google-chrome")),
            {"way": "sent", "link": "https://a.example/x", "fox": False, "app": False, "sock": "s"},
        )
        self.assertNotIn("sock", undo.sent(page, self.going(wm_class="google-chrome")))
        self.assertTrue(undo.sent(page, self.going(wm_class="firefox"))["fox"])
        self.assertEqual(
            undo.sent({"kind": "open file", "send": "files", "value": [__file__]}, self.going()),
            {"way": "sent", "program": "org.gnome.Evince.desktop", "files": [__file__]},
        )
        # it never left the laptop
        self.assertEqual(
            undo.sent(
                {"kind": "copied file", "send": "files", "value": [__file__]},
                self.going(look="item"),
            ),
            {"way": "sent"},
        )
        self.assertEqual(
            undo.sent({"kind": "screenshot", "send": "app", "value": ""}, self.going(None)),
            {"way": "sent"},
        )
        self.assertIsNone(
            undo.sent({"kind": "copied text", "send": "text", "value": "x"}, self.going(None))
        )

    def test_opens_again(self):
        from athena import undo

        with mock.patch.object(undo, "desktop", lambda a: a and "/apps/" + a):
            self.assertEqual(
                undo.order({"program": "e.desktop", "files": ["/a.pdf"]}),
                ["gio", "launch", "/apps/e.desktop", "/a.pdf"],
            )
        with mock.patch.object(undo, "desktop", lambda a: None):
            self.assertEqual(undo.order({"files": ["/a.pdf"]}), ["xdg-open", "/a.pdf"])
            self.assertIsNone(undo.order({}))
        self.assertIsNone(undo.desktop("../x.desktop"))
        with mock.patch.object(undo.bring, "window", lambda u, app: [u, app]):
            self.assertEqual(
                undo.order({"link": "https://a.example/"}), ["https://a.example/", False]
            )

    def test_what_came(self):
        from athena import undo

        got = []
        with mock.patch.object(undo, "offer", got.append):
            undo.came(
                {"app": "a.b", "url": "https://x.example/", "title": "never this"}, 5, "closed"
            )
            undo.came({"call": True}, 5, None)
            undo.came({"copied": "text"}, 5, None)
        self.assertEqual(
            got,
            [
                {
                    "way": "received",
                    "since": 5,
                    "again": {
                        "app": "a.b",
                        "copied": False,
                        "closed": True,
                        "url": "https://x.example/",
                    },
                }
            ],
        )

    def test_once(self):
        """Taken by the first who comes; nothing of it stays."""
        from athena import undo

        asked = []
        with (
            mock.patch.object(undo.pick, "RUN", self.dir),
            mock.patch.object(asone, "ask", lambda q, *a: asked.append(q["ask"])),
            mock.patch.object(door, "tell", lambda *a, **k: (None, {"ok": True})),
        ):
            undo.note().write_text(
                json.dumps({"way": "received", "since": 1, "again": {"app": "a"}})
            )
            self.assertEqual((undo.main(), undo.main()), ("back", "nothing"))
        self.assertIn("again", asked)
        self.assertEqual(list(self.dir.glob("undo*")), [])

    def test_the_phone_presses(self):
        for on in (True, False):
            with mock.patch.object(door, "tell", lambda *a, **k: (None, {"ok": on})):
                self.assertEqual(self.knock({"t": "undo"})["ok"], on)


class Switches(Near):
    def setUp(self):
        super().setUp()
        self.conf = self.dir / "config.json"
        p = mock.patch.dict(os.environ, {"ATHENA_CONFIG": str(self.conf)})
        p.start()
        self.addCleanup(p.stop)

    def test_off_at_first(self):
        self.conf.write_text('{"phone": "abc", "one_clipboard": "yes"}')
        self.assertEqual(
            self.knock({"t": "switches"}), {"t": "begun", "ok": True, "clip": False, "leave": False}
        )
        self.assertEqual(
            self.knock({"t": "switches", "set": {"clip": True, "phone": True, "leave": "x"}})[
                "clip"
            ],
            True,
        )
        self.assertEqual(json.loads(self.conf.read_text()), {"phone": "abc", "one_clipboard": True})
        self.assertEqual(self.conf.stat().st_mode & 0o777, 0o600)

    def test_settings_with_a_mistake(self):
        self.conf.write_text("{oops")
        self.assertFalse(self.knock({"t": "switches", "set": {"clip": True}})["ok"])
        self.assertEqual(self.conf.read_text(), "{oops")

    def test_clipboard(self):
        """Nothing moves while it is off, and only so much text at once."""
        sent, got = [], []
        with (
            mock.patch.object(asone, "ask", lambda q, *a: sent.append(q["text"]) or {}),
            mock.patch.object(
                door, "tell", lambda sock, t, **m: (None, got.append(m) or {"ok": True})
            ),
        ):
            asone.clip("a")
            self.assertTrue(self.knock({"t": "clip", "text": "a"})["off"])
            self.assertEqual((sent, got), ([], []))
            asone.switch(clip=True)
            asone.clip("a")
            asone.clip("  ")
            asone.clip("x" * 30_001)
            self.assertEqual(sent, ["a"])
            self.assertTrue(self.knock({"t": "clip", "text": "b"})["ok"])
            self.assertFalse(self.knock({"t": "clip", "text": ""})["ok"])
            self.assertEqual(got, [{"do": "copy", "text": "b"}])

    def test_has_it_left(self):
        def run(answers):
            def f(*cmd):
                return (
                    '[{"gateway": "g"}]'
                    if cmd[0] == "ip"
                    else "2 bytes from"
                    if cmd[-1] in answers
                    else ""
                )

            return f

        with (
            mock.patch.object(asone, "places", lambda: ["192.0.2.1"]),
            mock.patch.object(asone.socket, "create_connection", side_effect=OSError),
        ):
            for answers, want in ((["192.0.2.1", "g"], 0), (["g"], 1), ([], 2)):
                with mock.patch.object(asone, "run", run(answers)):
                    self.assertEqual(asone.away(0), want)
        with mock.patch.object(asone, "places", lambda: []):
            self.assertEqual(asone.away(0), 2)


class News(Near):
    ONE = {
        "t": "news",
        "id": "7",
        "app": "Chat",
        "title": "Asha",
        "text": "Tea?",
        "reply": True,
        "more": "x",
    }

    def test_passed_on(self):
        from athena import news

        got = []
        with (
            mock.patch.object(
                door,
                "tell",
                lambda sock, wait, **m: got.append((sock, m)) or (mock.Mock(), {"ok": True}),
            ),
            mock.patch.object(news, "locked", lambda: False),
        ):
            self.assertTrue(self.knock(self.ONE)["shown"])
        self.assertEqual(got, [("news.sock", {k: v for k, v in self.ONE.items() if k != "more"})])

    def test_not_over_a_locked_screen(self):
        from athena import news

        with (
            mock.patch.object(door, "tell", side_effect=AssertionError),
            mock.patch.object(news, "locked", lambda: True),
        ):
            self.assertFalse(self.knock(self.ONE)["shown"])

    def test_reply(self):
        """It says so when nothing was sent."""
        from athena import news

        for said, want in (
            ("not there\nreplied\n", None),
            ("gone\n", "gone on the phone"),
            ("None\n", "Not sent"),
            ("", "Not sent"),
        ):
            with mock.patch.object(
                news.subprocess, "run", lambda *a, **k: mock.Mock(stdout=said)
            ) as _:
                wrong = news.send("7", "yes")
            self.assertIsNone(wrong) if want is None else self.assertIn(want, wrong)


class Ready(unittest.TestCase):
    def test_the_compiled_settings_are_the_written_ones(self):
        """The desktop reads only the compiled file. An old one makes a new shortcut silently do
        nothing."""
        import shutil, subprocess, tempfile
        from pathlib import Path

        if not shutil.which("glib-compile-schemas"):
            self.skipTest("nothing here to compile them")
        at = Path(__file__).resolve().parent / "shell-ext/schemas"
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(
                ["glib-compile-schemas", "--strict", f"--targetdir={d}", str(at)], check=True
            )
            self.assertEqual(
                (Path(d) / "gschemas.compiled").read_bytes(),
                (at / "gschemas.compiled").read_bytes(),
                "run glib-compile-schemas shell-ext/schemas",
            )


if __name__ == "__main__":
    unittest.main()
