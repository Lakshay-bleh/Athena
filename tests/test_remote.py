"""The phone from here and the laptop from the phone. No real player, no real desktop and no real
phone is ever reached: all three are stand-ins."""

import hashlib, hmac, json, os, socket, struct, subprocess, tempfile, threading, unittest
from pathlib import Path
from unittest import mock
from athena import asone, door, pick, remote

KEY = b"\x07" * 32
SONG = {
    "dest": "org.mpris.MediaPlayer2.stand_in",
    "name": "stand_in",
    "title": "A song",
    "playing": False,
}


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.conf = self.dir / "config.json"
        self.did = []
        p = mock.patch.dict(os.environ, {"ATHENA_CONFIG": str(self.conf)})
        p.start()
        self.addCleanup(p.stop)
        for o, k, v in (
            (door, "RUN", self.dir),
            (asone, "AT", self.dir / "at"),
            (asone, "places", lambda: []),
            (
                pick,
                "players",
                lambda: [SONG, {**SONG, "dest": SONG["dest"] + "2", "playing": True}],
            ),
            (pick, "_bus", lambda *a: self.did.append(a) or ""),
        ):
            p = mock.patch.object(o, k, v)
            p.start()
            self.addCleanup(p.stop)

    def visit(self, *say):
        """The phone at the real door: its line, and what it hears first."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        a, b = socket.socketpair()
        a.settimeout(5)
        self.addCleanup(a.close)
        self.over = threading.Thread(target=self.serve, args=(b,), daemon=True)
        self.over.start()
        theirs, mine = door.exact(a, 16), os.urandom(16)
        a.sendall(mine)
        box = AESGCM(hmac.new(KEY, b"athena door" + theirs + mine, hashlib.sha256).digest())
        self.n = self.got = 0

        def send(m):
            c = box.encrypt(struct.pack(">IQ", 1, self.n), b"\0" + json.dumps(m).encode(), None)
            self.n += 1
            a.sendall(struct.pack(">I", len(c)) + c)

        def hear():
            m = json.loads(
                box.decrypt(
                    struct.pack(">IQ", 0, self.got),
                    door.exact(a, struct.unpack(">I", door.exact(a, 4))[0]),
                    None,
                )[1:]
            )
            self.got += 1
            return m

        try:
            for m in say:
                send(m)
        except BrokenPipeError:
            pass  # it said no to the first and hung up; the answer is still there to be heard
        self.send, self.line = send, a
        return hear()

    def serve(self, c):
        try:
            door.visit(c, KEY, None)
        except OSError:
            pass


class Commands(Base):
    def test_only_what_was_written_down(self):
        self.assertEqual(self.visit({"t": "commands"})["commands"], [])
        out = self.dir / "ran"
        remote.keep("Mark", f"echo yes >> {out}")
        (one,) = self.visit({"t": "commands"})["commands"]
        self.assertEqual(one["name"], "Mark")
        self.assertNotIn("echo", json.dumps(one))  # the phone hears only the name
        with mock.patch.object(remote.subprocess, "Popen") as ran:
            for bad in (None, "", "Mark", f"echo no >> {out}", ["x"], {"a": 1}, one["id"][:-1]):
                self.assertFalse(
                    self.visit({"t": "run", "id": bad, "line": "echo no", "command": "echo no"})[
                        "ok"
                    ],
                    bad,
                )
            ran.assert_not_called()
            self.assertTrue(self.visit({"t": "run", "id": one["id"], "line": "echo no"})["ok"])
            self.assertEqual(ran.call_args[0][0], ["sh", "-c", f"echo yes >> {out}"])
            remote.keep("Mark", "echo other")
            self.assertIn("changed", self.visit({"t": "run", "id": one["id"]})["why"])
            self.assertEqual(ran.call_count, 1)
        remote.keep("Mark", "")
        self.assertEqual(remote.commands(), {})
        self.assertNotIn("commands", json.loads(self.conf.read_text()))

    def test_settings_with_a_mistake(self):
        self.conf.write_text('{"commands": ')
        self.assertEqual(remote.commands(), {})
        with self.assertRaises(ValueError):
            remote.keep("a", "b")
        self.assertEqual(self.conf.read_text(), '{"commands": ')
        self.conf.write_text('{"commands": ["a"]}')
        self.assertEqual(remote.commands(), {})


class Media(Base):
    def test_looking_presses_nothing(self):
        a = self.visit({"t": "media", "do": "look"})
        self.assertEqual([p["playing"] for p in a["players"]], [True, False])
        self.assertEqual(self.did, [])

    def test_a_press_for_one(self):
        self.visit({"t": "media", "do": "next"})
        self.visit({"t": "media", "do": "play", "player": SONG["dest"]})
        self.assertEqual(
            self.did,
            [
                (SONG["dest"] + "2", "org.mpris.MediaPlayer2.Player.Next"),
                (SONG["dest"], "org.mpris.MediaPlayer2.Player.PlayPause"),
            ],
        )
        self.assertFalse(
            self.visit({"t": "media", "do": "play", "player": "org.example.Anything"})["ok"]
        )
        self.assertEqual(len(self.did), 2)


class Touch(Base):
    def desk(self, ok=lambda m: True):
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(str(self.dir / "card.sock"))
        srv.listen()
        self.addCleanup(srv.close)
        self.saw = []

        def serve():
            while True:
                try:
                    c, _ = srv.accept()
                except OSError:
                    return
                with c, c.makefile("r") as f:
                    for l in f:
                        m = json.loads(l)
                        self.saw.append(m)
                        c.sendall((json.dumps({"ok": ok(m)}) + "\n").encode())
                self.saw.append("gone")

        threading.Thread(target=serve, daemon=True).start()

    def on(self, yes=True):
        self.conf.write_text(json.dumps({"phone_mouse": yes}))

    def test_a_finger(self):
        self.on()
        self.desk()
        self.assertEqual(self.visit({"t": "touch"}), {"t": "touch"})
        for m in (
            {"move": [3, -2]},
            {"move": [1e9, 0]},
            {"move": ["a", 1]},
            {"button": "left", "is": "tap"},
            {"button": "left", "is": "rm"},
            {"key": "Return"},
            {"key": "F1; ls"},
            {"text": "hé"},
            {"text": "x" * 501},
            {"do": "raise"},
            {"do": "over"},
        ):
            self.send(m)
        self.over.join(5)
        self.assertFalse(self.over.is_alive())
        self.assertEqual(
            [m for m in self.saw if m != "gone"],
            [
                {"do": "touch", "begin": True},
                *(
                    {"do": "touch", **m}
                    for m in (
                        {"move": [3, -2]},
                        {"move": [4000, 0]},
                        {"button": "left", "is": "tap"},
                        {"key": "Return"},
                        {"text": "hé"},
                    )
                ),
            ],
        )

    def test_a_locked_laptop(self):
        self.on()
        self.desk(lambda m: False)
        a = self.visit({"t": "touch"})
        self.assertEqual((a["t"], a["why"]), ("over", "Unlock the laptop first."))

    def test_locked_in_between(self):
        self.on()
        self.desk(lambda m: "move" not in m)
        self.visit({"t": "touch"})
        self.send({"move": [1, 1]})
        self.over.join(5)
        self.assertEqual(len([m for m in self.saw if m != "gone"]), 2)

    def test_off_until_it_is_switched_on(self):
        """Nothing is written down, or no, or something that isn't a yes: the pointer stays still,
        and the phone hears where the switch is."""
        self.desk()
        for conf in (
            None,
            "{}",
            '{"phone_mouse": false}',
            '{"phone_mouse": "true"}',
            '{"phone_mouse": 1}',
            '{"phone_mouse": ',
        ):
            if conf is not None:
                self.conf.write_text(conf)
            a = self.visit({"t": "touch"}, {"move": [5, 5]})
            self.assertEqual((a["t"], a["why"]), ("over", remote.OFF))
            self.assertEqual(self.visit({"t": "commands"})["off"], remote.OFF)
        self.assertEqual(
            [m for m in self.saw if m not in ("gone", {"do": "touch", "able": True})], []
        )
        self.on()
        self.assertEqual(self.visit({"t": "commands"})["off"], "")

    def test_switched_off_in_between(self):
        self.on()
        self.desk()
        self.visit({"t": "touch"})
        self.on(False)
        with mock.patch.object(remote.time, "monotonic", lambda: 1e9):
            self.send({"move": [1, 1]})
            self.over.join(5)
        self.assertFalse(self.over.is_alive())
        self.assertNotIn({"do": "touch", "move": [1, 1]}, self.saw)

    def test_a_desktop_that_cannot(self):
        """It has no such switch, so nobody is sent looking for it."""
        self.assertEqual(self.visit({"t": "touch"})["why"], remote.NEVER)
        self.on()
        self.assertEqual(self.visit({"t": "touch"})["why"], remote.NEVER)


class Wish(Base):
    def setUp(self):
        super().setUp()
        self.asked = Path(tempfile.mkdtemp()) / "asked"
        self.addCleanup(lambda: (self.asked.unlink(missing_ok=True), self.asked.parent.rmdir()))
        for p in (
            mock.patch.object(remote, "ASKED", self.asked),
            mock.patch.object(remote, "off", lambda: None if remote.allowed() else remote.OFF),
        ):
            p.start()
            self.addCleanup(p.stop)

    def test_the_phone_alone_changes_nothing(self):
        self.conf.write_text("{}")
        with mock.patch.object(remote.subprocess, "Popen") as p:
            for _ in range(3):
                self.assertEqual(
                    remote.wish({"yes": True, "phone_mouse": True}),
                    {"ok": True, "on": False, "asked": True},
                )
            p.assert_called_once()  # one question, however often it asks
        self.assertFalse(remote.allowed())

    def test_the_answer(self):
        for said, is_ in (("no", False), ("", False), ("yes", True)):
            self.conf.write_text("{}")
            with mock.patch.object(
                remote.subprocess, "run", return_value=mock.Mock(stdout=said + "\n")
            ):
                self.assertEqual(remote.allow(), is_)
            self.assertEqual(remote.allowed(), is_)
        self.assertTrue(remote.wish({})["on"])


class There(Base):
    def test_words(self):
        self.assertEqual(remote.percent({"percent": 81, "charging": True}), "81%, charging")
        self.assertEqual(remote.percent({"percent": 7}), "7%")
        self.assertEqual(remote.percent({"percent": "x"}), "")
        self.assertIsNone(remote.percent(None))
        with mock.patch.object(asone, "ask", lambda q, *a: self.did.append(q)):
            self.assertIn("didn't answer", remote.phone("media", "play")["wrong"])
        self.assertEqual(self.did, [{"ask": "media", "do": "play"}])


if __name__ == "__main__":
    unittest.main()
