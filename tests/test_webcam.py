import hashlib, hmac, json, os, socket, struct, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from athena import carry, door, own, webcam

ALL = {"decoder": "avdec_h264", "pipewire": True, "v4l2": True}
# stands in for GStreamer: it only writes down what comes
CAMERA = "import sys, struct\nf, o = sys.stdin.buffer, open(sys.argv[1], 'ab', 0)\nprint('ready', flush=True)\nwhile len(n := f.read(4)) == 4: o.write(n + f.read(struct.unpack('>I', n)[0]))\n"


class Visitor:
    """The phone's side of the door."""

    def __init__(self, key):
        self.s, there = socket.socketpair()
        self.s.settimeout(8)
        self.sent = self.got = 0

        def serve():
            try:
                door.visit(there, key, None)
            except Exception:
                pass  # the line ended

        self.door = threading.Thread(target=serve, daemon=True)
        self.door.start()
        theirs, mine = door.exact(self.s, 16), os.urandom(16)
        self.s.sendall(mine)
        self.box = AESGCM(hmac.new(key, b"athena door" + theirs + mine, hashlib.sha256).digest())

    def send(self, kind, body):
        c = self.box.encrypt(
            struct.pack(">IQ", 1, self.sent),
            bytes([kind]) + (json.dumps(body).encode() if isinstance(body, dict) else body),
            None,
        )
        self.sent += 1
        self.s.sendall(struct.pack(">I", len(c)) + c)

    def hear(self):
        (n,) = struct.unpack(">I", door.exact(self.s, 4))
        p = self.box.decrypt(struct.pack(">IQ", 0, self.got), door.exact(self.s, n), None)
        self.got += 1
        return json.loads(p[1:])


class Webcam(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.seen, self.place = self.dir / "seen", ("pipewire", "", "Athena")
        for o, k, v in (
            (webcam, "RUN", self.dir),
            (webcam, "where", lambda: self.place),
            (webcam, "tell", lambda text, stopped: None),
            (webcam, "open_camera", self.camera),
        ):
            p = mock.patch.object(o, k, v)
            p.start()
            self.addCleanup(p.stop)

    def camera(self, kind, dev):
        self.p = p = subprocess.Popen(
            [sys.executable, "-c", CAMERA, str(self.seen), "webcam.py"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        self.addCleanup(
            lambda: (p.poll() is None and p.kill(), p.wait(), p.stdin.close(), p.stdout.close())
        )
        p.stdout.readline()
        return p

    def pictures(self):
        b, out = self.seen.read_bytes(), []
        while b:
            (n,) = struct.unpack(">I", b[:4])
            out.append(b[4 : 4 + n])
            b = b[4 + n :]
        return out

    def test_from_start_to_end(self):
        v = Visitor(os.urandom(32))
        v.send(0, {"t": "webcam", "mic": False})
        a = v.hear()
        self.assertEqual((a["t"], a["ok"], a["name"], a["mic"]), ("begun", True, "Athena", False))
        self.assertEqual(webcam.running(), self.p.pid)
        v.send(0, {"t": "turn", "by": 90})
        v.send(4, b"\1whole")
        v.send(4, b"\0next")
        self.assertEqual([v.hear(), v.hear()], [{"t": "here"}, {"t": "ok"}])
        self.assertEqual(v.hear(), {"t": "ok"})
        end = time.time() + 5
        while (not self.seen.exists() or len(self.pictures()) < 3) and time.time() < end:
            time.sleep(0.02)
        self.assertEqual(self.pictures(), [b'\0{"t": "turn", "by": 90}', b"\4\1whole", b"\4\0next"])
        v.send(0, {"t": "over"})
        v.door.join(6)
        self.assertFalse(v.door.is_alive())
        self.assertIsNotNone(self.p.poll())
        self.assertIsNone(webcam.running())

    def test_the_laptop_ends_it(self):
        """ "Stop" here, or a camera program that died: the phone hears it and switches its camera
        off."""
        v = Visitor(os.urandom(32))
        v.send(0, {"t": "webcam"})
        v.hear()
        self.assertTrue(webcam.stop())
        self.assertEqual(v.hear()["t"], "over")
        v.s.close()
        v.door.join(6)
        self.assertFalse(v.door.is_alive())
        self.assertFalse(webcam.stop())

    def test_the_phone_is_gone(self):
        v = Visitor(os.urandom(32))
        v.send(0, {"t": "webcam"})
        v.hear()
        v.s.close()
        v.door.join(6)
        self.assertFalse(v.door.is_alive())
        self.assertIsNotNone(self.p.poll())

    def test_not_possible_here(self):
        self.place = None, "", "Something is missing"
        v = Visitor(os.urandom(32))
        v.send(0, {"t": "webcam"})
        self.assertEqual(v.hear(), {"t": "begun", "ok": False, "why": "Something is missing"})
        with mock.patch.object(door.sys, "platform", "win32"):
            v = Visitor(os.urandom(32))
            v.send(0, {"t": "webcam"})
            self.assertIn("Linux", v.hear()["why"])

    def test_late_pictures_are_dropped(self):
        """When the camera can't follow, the line is emptied and goes on with a whole picture; how
        the phone is held still comes through."""
        go, out, asked = threading.Event(), [], []

        class Slow:
            def write(self, b):
                go.wait(5)
                out.append(b[4:])

            def flush(self):
                pass

        f = webcam.Feed(Slow(), lambda: asked.append(1), lambda: None)
        f.put(b"\4\0early")
        self.assertEqual(len(asked), 1)  # nothing to build on yet
        f.put(b"\4\1first")
        time.sleep(0.1)
        for i in range(f.MOST):
            f.put(b"\4\0" + bytes([i]))
        f.put(b"\0turn")
        f.put(b"\4\0late")
        f.put(b"\4\0later")
        self.assertEqual(len(asked), 3)
        f.put(b"\4\1new")
        go.set()
        end = time.time() + 5
        while len(out) < 3 and time.time() < end:
            time.sleep(0.01)
        f.end()
        f.thread.join(2)
        self.assertEqual(out, [b"\4\1first", b"\0turn", b"\4\1new"])

    def test_nobody_looks(self):
        u = webcam.Unused(0)
        self.assertFalse(u.over(False, 599))
        self.assertTrue(u.over(False, 601))
        u = webcam.Unused(0)
        self.assertFalse(u.over(True, 500))
        self.assertFalse(u.over(False, 670))
        self.assertTrue(u.over(False, 681))


class Place(unittest.TestCase):
    def where(self, loops, camera="", has=ALL):
        with (
            mock.patch.object(webcam, "loopbacks", lambda: loops),
            mock.patch.object(own, "CAMERA", camera),
        ):
            return webcam.where(has)

    def test_the_hands_camera_stays_free(self):
        both = [("/dev/video10", "Redmi"), ("/dev/video11", "Second")]
        self.assertEqual(self.where(both), ("v4l2", "/dev/video11", "Second"))
        self.assertEqual(self.where(both[:1]), ("pipewire", "", "Athena"))
        self.assertEqual(self.where(both, "/dev/video0"), ("v4l2", "/dev/video10", "Redmi"))
        self.assertEqual(self.where(both, "/dev/video10")[1], "/dev/video11")

    def test_what_is_missing(self):
        for lack, word in (
            ({"decoder": None}, "gstreamer1.0-libav"),
            ({"pipewire": False}, "gstreamer1.0-pipewire"),
        ):
            kind, _, why = self.where([], has={**ALL, **lack})
            self.assertIsNone(kind)
            self.assertIn(word, why)
        with mock.patch.object(webcam, "look", lambda: None):
            self.assertIn("python3-gst-1.0", self.where([], has=None)[2])

    def test_a_thrown_camera_app(self):
        """The phone starts only when the laptop says that it can take the picture."""
        from tests.test_judge import FakePhone, FakeCard

        for place, says in ((("pipewire", "", "Athena"), True), ((None, "", "Missing"), False)):
            with (
                mock.patch.object(webcam, "where", lambda: place),
                mock.patch.object(carry.time, "sleep", lambda s: None),
                mock.patch.object(carry.diary, "note"),
            ):
                said = []
                c = carry.Bring(FakePhone(), carry.Judge("phone"), FakeCard())
                c.phone.say = lambda **m: said.append(m)
                c.ready.set()
                c.what, c.found = (
                    {"app": "org.example.camera", "label": "Camera", "webcam": True},
                    None,
                )
                how = c.land_laptop()
                self.assertEqual({"t": "landed", "webcam": True} in said, says)
                self.assertEqual(how, "opened" if says else "Missing")


if __name__ == "__main__":
    unittest.main()
