import contextlib, hashlib, hmac, io, json, os, queue, socket, struct, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
from athena import asone, door, keyed, keys


class FitTest(unittest.TestCase):
    """The frame lies exactly on the phone's picture in its window."""

    R = 1080 / 2340

    def test_the_window_as_it_opens(self):
        self.assertEqual(keyed.fit((100, 120, 378, 867), self.R), (100, 168, 378, 819))
        self.assertEqual(keyed.fit((0, 0, 378, 819), self.R), (0, 0, 378, 819))

    def test_stretched_by_hand(self):
        x, y, w, h = keyed.fit((100, 120, 900, 867), self.R, 47)
        self.assertAlmostEqual(w / h, self.R, 2)
        self.assertEqual((y, h, x + w / 2), (167, 820, 550))
        x, y, w, h = keyed.fit((0, 0, 300, 900), self.R)
        self.assertEqual((x, w), (0, 300))

    def test_a_turned_phone(self):
        self.assertEqual(keyed.fit((0, 0, 1000, 500), self.R), (0, 38, 1000, 462))


class Phone:
    """What Line.java and Keys.java do, as far as the laptop sees it."""

    def __init__(self, key, hello):
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        self.heard, self.hello, self.key = queue.Queue(), hello, key
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        try:
            self.c, _ = self.srv.accept()
            mine = os.urandom(16)
            self.c.sendall(mine)
            self.box = AESGCM(
                hmac.new(
                    self.key, b"athena line" + mine + door.exact(self.c, 16), hashlib.sha256
                ).digest()
            )
            self.sent = n = 0
            while True:
                (size,) = struct.unpack(">I", door.exact(self.c, 4))
                m = json.loads(
                    self.box.decrypt(struct.pack(">IQ", 0, n), door.exact(self.c, size), None)[1:]
                )
                n += 1
                if m.get("ask"):
                    self.asked = m
                    self.say(self.hello)
                elif m.get("t") != "here":
                    self.heard.put(m)
        except OSError:
            self.heard.put("closed")

    def say(self, m):
        c = self.box.encrypt(struct.pack(">IQ", 1, self.sent), b"\0" + json.dumps(m).encode(), None)
        self.sent += 1
        self.c.sendall(struct.pack(">I", len(c)) + c)


class Keys(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        d = Path(d.name)
        for o, k, v in (
            (door, "NOTE", d / "door.json"),
            (door, "LINE", d / "line"),
            (asone, "AT", d / "at"),
            (asone, "places", lambda: ["127.0.0.1"]),
        ):
            p = mock.patch.object(o, k, v)
            p.start()
            self.addCleanup(p.stop)
        door.keep(key="ab" * 32, port=5000)

    def start(self, hello={"t": "keys", "ok": True, "w": 1080, "h": 2400}, **more):
        phone = Phone(b"\xab" * 32, hello)
        self.addCleanup(phone.srv.close)
        door.LINE.write_text(str(phone.port))
        said = queue.Queue()
        r, w = os.pipe()
        self.w = os.fdopen(w, "w", buffering=1)
        self.addCleanup(lambda: self.w.closed or self.w.close())
        self.err = io.StringIO()
        p = mock.patch.object(keys.pass_on, "__defaults__", (more.get("quiet", 180),))
        p.start()
        self.addCleanup(p.stop)
        lines = os.fdopen(r)
        self.addCleanup(lines.close)
        t = threading.Thread(target=keys.main, args=(said.put, lines), daemon=True)
        t.start()
        self.addCleanup(lambda: (self.w.closed or self.w.close(), t.join(4)))
        return phone, said

    def type(self, *m):
        [self.w.write(json.dumps(x) + "\n") for x in m]

    def test_typing_and_pointing(self):
        phone, said = self.start()
        on = said.get(timeout=5)
        self.assertEqual((on["t"], on["ratio"]), ("on", 0.45))
        self.assertEqual(phone.asked, {"ask": "keys"})
        self.type(
            {"m": [0.1, 0.1]},
            {"m": [0.2, 0.3]},
            {"down": [0.2, 0.3]},
            {"up": [0.2, 0.3]},
            {"text": "m"},
            {"text": "i"},
            {"key": "Return"},
            {"nonsense": 1},
        )
        got = []
        while not got or "key" not in got[-1]:
            got.append(phone.heard.get(timeout=5))
        self.assertEqual("".join(m.get("text", "") for m in got), "mi")
        self.assertEqual([m for m in got if "m" in m][-1], {"m": [0.2, 0.3]})
        self.assertLess(
            next(i for i, m in enumerate(got) if "down" in m),
            next(i for i, m in enumerate(got) if "up" in m),
        )
        phone.say({"t": "why", "text": "Tap a text box first"})
        self.assertEqual(said.get(timeout=5), {"t": "why", "text": "Tap a text box first"})
        self.w.close()
        self.assertEqual(phone.heard.get(timeout=5), {"do": "over"})
        self.assertEqual(said.get(timeout=5), {"t": "over", "text": ""})
        self.assertEqual(phone.heard.get(timeout=5), "closed")

    def test_the_phone_ends_it(self):
        phone, said = self.start()
        said.get(timeout=5)
        phone.say({"t": "over", "why": "The phone was locked"})
        self.assertEqual(said.get(timeout=5)["text"], "The phone was locked")
        self.assertEqual(phone.heard.get(timeout=5), "closed")

    def test_the_phone_is_gone(self):
        phone, said = self.start()
        said.get(timeout=5)
        phone.c.shutdown(socket.SHUT_RDWR)
        self.assertIn("went away", said.get(timeout=5)["text"])

    def test_it_ends_by_itself(self):
        phone, said = self.start(quiet=0.1)
        said.get(timeout=5)
        self.assertIn("wasn't used", said.get(timeout=5)["text"])
        self.assertEqual(phone.heard.get(timeout=5), {"do": "over"})

    def test_not_now(self):
        for hello, word in (
            ({"t": "keys", "ok": False, "why": "Unlock the phone first"}, "Unlock"),
            ({"t": "failed"}, "Update"),
        ):
            _, said = self.start(hello)
            m = said.get(timeout=5)
            self.assertEqual(m["t"], "over")
            self.assertIn(word, m["text"])

    def test_nothing_typed_is_written_down(self):
        with (
            contextlib.redirect_stderr(io.StringIO()) as err,
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            phone, said = self.start()
            said.get(timeout=5)
            self.type({"text": "tulip"})
            self.w.write('{"text": "tulip\n')
            phone.heard.get(timeout=5)
            phone.c.shutdown(socket.SHUT_RDWR)
            said.get(timeout=5)
        self.assertNotIn("tulip", err.getvalue() + out.getvalue())
        self.assertFalse([f for f in door.NOTE.parent.iterdir() if b"tulip" in f.read_bytes()])

    def test_bundles(self):
        self.assertEqual(
            keys.bundle(
                [
                    {"scroll": [0.1, 0.1, 0, 1]},
                    {"scroll": [0.2, 0.2, 0, 2]},
                    {"text": "a"},
                    {"m": [0, 0]},
                    {"text": "b"},
                ]
            ),
            [{"scroll": [0.2, 0.2, 0, 3]}, {"text": "a"}, {"m": [0, 0]}, {"text": "b"}],
        )


if __name__ == "__main__":
    unittest.main()
