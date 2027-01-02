import base64, contextlib, hashlib, hmac, io, json, os, queue, socket, struct, tempfile, threading
import time, unittest
from pathlib import Path
from unittest import mock
from athena import asone, door, iphone, mates, meet, others, own, where


def again(key, secret):
    return hmac.new(bytes.fromhex(key), b"athena again" + secret, hashlib.sha256).hexdigest()


class Folder(unittest.TestCase):
    """The laptop's side with files of its own. No phone, no systemd."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        (self.dir / "units").mkdir()
        (self.dir / "units/athena-door.socket").touch()
        self.conf = self.dir / "config.json"
        self.sys = []
        for o, k, v in (
            (door, "NOTE", self.dir / "door.json"),
            (door, "LINE", self.dir / "line"),
            (door, "UNITS", self.dir / "units"),
            (asone, "AT", self.dir / "at"),
            (where, "SEEN", self.dir / "seen"),
            (where, "KNOCKED", self.dir / "at"),
            (iphone, "NOTE", self.dir / "iphone.json"),
            (others, "first", others.First()),  # test_mac puts another one there
            (door.subprocess, "run", lambda cmd, **k: self.sys.append(cmd)),
        ):
            p = mock.patch.object(o, k, v)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ, {"ATHENA_CONFIG": str(self.conf)})
        p.start()
        self.addCleanup(p.stop)

    def config(self):
        return json.loads(self.conf.read_text())

    def asks(self, id_="a1" * 8, name="Pixel", **more):
        return {"pair": id_, "name": name, "line": 40123, **more}

    def quiet(self, do, *a):
        with contextlib.suppress(Exception):
            do(*a)


class Meeting(Folder):
    def test_the_first_phone(self):
        a, e = meet.greet(self.asks(), b"s" * 32, "192.168.1.7")
        self.assertEqual((a["t"], e["name"]), ("paired", "Pixel"))
        self.assertRegex(a["door"]["key"], "^[0-9a-f]{64}$")
        self.assertEqual(
            (door.LINE.read_text(), asone.AT.read_text(), self.config()),
            ("40123", "192.168.1.7", {"phone_name": "Pixel"}),
        )
        self.assertEqual(door.NOTE.stat().st_mode & 0o777, 0o600)

    def test_again_changes_nothing(self):
        """The key stays, and so do the settings and a name somebody typed."""
        first, _ = meet.greet(self.asks(), b"s" * 32, "192.168.1.7")
        self.conf.write_text(
            json.dumps({"phone": "k1", "phone_name": "the Pixel", "camera": "/dev/video0"})
        )
        self.sys.clear()
        again, e = meet.greet(self.asks(), b"t" * 32, "192.168.1.9")
        self.assertEqual((again, e["t"]), (first, "met"))
        self.assertEqual(
            self.config(), {"phone": "k1", "phone_name": "the Pixel", "camera": "/dev/video0"}
        )
        self.assertEqual(self.sys, [])

    def test_known_from_a_throw(self):
        """A phone that learned the key before there was a code proves it with that key."""
        door.keep(key="cd" * 32, port=5000)
        door.LINE.write_text("40123")
        a, e = meet.greet(self.asks(again=again("cd" * 32, b"s" * 32)), b"s" * 32, "10.0.0.2")
        self.assertEqual((e["t"], a["door"]["key"]), ("met", "cd" * 32))

    def second(self, secret=b"s" * 32, **more):
        return meet.greet(self.asks("b2" * 8, "Nokia", **more), secret, "192.168.1.8")

    def test_a_second_phone_takes_nothing_from_the_first(self):
        first, _ = meet.greet(self.asks(), b"s" * 32, "192.168.1.7")
        before = door.NOTE.read_text(), door.LINE.read_text(), self.conf.read_text()
        a, e = self.second()
        self.assertEqual((a["t"], a["throws"], e["now"]), ("paired", "Pixel", "Pixel"))
        self.assertNotEqual(a["door"]["key"], first["door"]["key"])
        self.assertEqual(a["door"]["port"], first["door"]["port"])
        self.assertEqual(
            (door.NOTE.read_text(), door.LINE.read_text(), self.conf.read_text()), before
        )
        self.assertEqual([p["name"] for p in others.all_()], ["Nokia"])
        self.assertEqual(others.file().stat().st_mode & 0o777, 0o600)
        # its number alone isn't worth its key
        self.assertNotEqual(self.second()[0]["door"]["key"], a["door"]["key"])
        key = others.all_()[0]["key"]
        self.assertEqual(self.second(again=again(key, b"s" * 32))[0]["door"]["key"], key)

    def test_what_an_older_athena_wrote_goes_on(self):
        """The files as they lie on a laptop today, before this version: nothing is asked and
        nothing changes, and a second phone comes beside it."""
        old = {"key": "ab" * 32, "port": 41234, "phone": "a1" * 8, "post": True}
        door.NOTE.write_text(json.dumps(old))
        door.LINE.write_text("40123")
        asone.AT.write_text("192.168.1.7")
        self.conf.write_text('{"phone_name": "my S26", "phone": "kde1"}')
        door.NOTE.with_name("computers.json").write_text(
            json.dumps(
                {
                    "all": [
                        {
                            "id": "c3" * 8,
                            "name": "Shelf",
                            "key": "cd" * 32,
                            "port": 5001,
                            "host": "10.0.0.9",
                        }
                    ]
                }
            )
        )
        self.assertEqual(
            [(x["name"], x["kind"]) for x in meet.known()["all"]],
            [("my S26", "phone"), ("Shelf", "computer")],
        )
        self.second()
        self.assertEqual(json.loads(door.NOTE.read_text()), old)
        self.assertEqual(mates.all_()[0]["key"], "cd" * 32)
        a, e = meet.greet(self.asks(name="S26"), b"t" * 32, "192.168.1.7")  # it scans once more
        self.assertEqual((a["door"]["key"], e.get("now")), ("ab" * 32, None))

    def test_to_the_other_phone_and_back(self):
        meet.greet(self.asks(), b"s" * 32, "192.168.1.7")
        asone.settle(phone="kde1")
        door.keep(post=True)
        start = json.loads(door.NOTE.read_text()), self.config()
        key = self.second()[0]["door"]["key"]
        self.assertTrue(others.use("b2" * 8))
        self.assertEqual(
            (door.note()["key"], self.config(), asone.AT.read_text(), where.before()),
            (key, {"phone_name": "Nokia"}, "192.168.1.8", ["192.168.1.8"]),
        )
        self.assertEqual([p["name"] for p in others.all_()], ["Pixel"])
        self.assertIn(["systemctl", "--user", "stop", "athena-door.service"], self.sys)
        self.assertTrue(others.use("a1" * 8))
        self.assertEqual((json.loads(door.NOTE.read_text()), self.config()), start)
        self.assertFalse(others.use("f0" * 8))
        self.conf.write_text("{oops")
        with self.assertRaises(ValueError):
            others.use("b2" * 8)
        self.assertEqual(door.note()["phone"], "a1" * 8)
        self.assertEqual([p["name"] for p in others.all_()], ["Nokia"])

    def test_remove(self):
        meet.greet(self.asks(), b"s" * 32, "192.168.1.7")
        was = door.note()["key"]
        self.second()
        meet.remove("a1" * 8)  # the next one takes its place
        self.assertEqual((door.note()["phone"], others.all_()), ("b2" * 8, []))
        meet.remove("b2" * 8)
        self.assertEqual(meet.known()["all"], [])
        self.assertNotIn(door.note()["key"], (was,))
        self.assertEqual(self.config(), {})

    def test_a_second_phone_at_the_door(self):
        """It gets in with its own key, brings things, and hears why it can't be thrown to."""
        meet.greet(self.asks(), b"s" * 32, "192.168.1.7")
        first = bytes.fromhex(door.note()["key"])
        key = self.second()[0]["door"]["key"]

        def ask(key, **m):
            a, b = socket.socketpair()
            kept = []
            add = lambda *x: kept.append(x[3]) or 1
            t = threading.Thread(
                target=self.quiet, args=(door.visit, b, first, add, lambda *a: None)
            )
            t.start()
            with a:
                a.settimeout(3)
                theirs, mine = door.exact(a, 16), os.urandom(16)
                a.sendall(mine)
                w = mates.Wire(a, mates.fresh(bytes.fromhex(key), b"athena door", theirs, mine), 1)
                w.say(**m)
                try:
                    if m["t"] == "sheet":
                        w.send(b"jpeg", 1)
                    return w.hear(), kept
                except OSError:
                    return None, kept
                finally:
                    a.close()
                    t.join(3)

        for k in (key, first.hex()):
            self.assertEqual(
                ask(k, t="sheet", book="b", page=1), ({"t": "kept", "pages": 1}, [b"jpeg"])
            )
        said = ask(key, t="throw")[0]
        self.assertFalse(said["ok"])
        self.assertIn("throws to Pixel", said["why"])
        self.assertEqual(ask(key, t="check")[0]["state"], "you")
        self.assertIsNone(ask("ee" * 32, t="sheet")[0])  # a stranger hears nothing
        meet.remove("b2" * 8)
        self.assertIsNone(ask(key, t="sheet")[0])

    def test_no_nonsense(self):
        for a in (
            {},
            self.asks("xyz"),
            {**self.asks(), "line": 80},
            {**self.asks(), "line": "40123"},
        ):
            with self.assertRaises(ValueError):
                meet.greet(a, b"s" * 32, "10.0.0.2")
        self.assertFalse(door.NOTE.exists())
        self.assertEqual(
            meet.greet(self.asks(name="\n A\u202e  B" + "x" * 90), b"s" * 32, "10.0.0.2")[1][
                "name"
            ][:4],
            "A Bx",
        )

    def test_a_mistake_in_the_settings_stays(self):
        self.conf.write_text("{oops")
        e = meet.greet(self.asks(), b"s" * 32, "10.0.0.2")[1]
        self.assertEqual((e["t"], e["mistake"]), ("met", True))
        self.assertEqual(self.conf.read_text(), "{oops")

    def test_addresses(self):
        out = [
            {"ifname": n, "addr_info": [{"local": a}]}
            for n, a in (
                ("docker0", "172.17.0.1"),
                ("eth0", "192.168.7.3"),
                ("wlan0", "192.168.1.4"),
                ("lo", "127.0.0.1"),
                ("ppp0", "81.2.3.4"),
            )
        ]
        with mock.patch.object(
            asone,
            "run",
            lambda *a: (
                "default via 192.168.1.1 dev wlan0 proto dhcp\n"
                if "route" in a
                else json.dumps(out)
            ),
        ):
            self.assertEqual(meet.hosts(), ["192.168.1.4", "192.168.7.3"])

    def test_the_code_is_what_the_phone_reads(self):
        import cv2, numpy as np

        text = meet.code(["192.168.1.4", "10.0.0.2"], 40000, bytes(range(32)))
        a = text.split(" ")
        self.assertEqual(
            (len(a), a[0], a[1], a[2]), (6, "ATHENA1", "laptop,192.168.1.4,10.0.0.2", "40000")
        )
        self.assertRegex(a[4], "^[0-9a-f]{16}$")
        self.assertEqual(base64.urlsafe_b64decode(a[3] + "="), bytes(range(32)))
        im = cv2.imdecode(np.frombuffer(meet.drawn(text), np.uint8), 0)
        eyes = cv2.QRCodeDetector(), cv2.QRCodeDetectorAruco()  # each misses a few
        self.assertIn(text, [e.detectAndDecode(im)[0] for e in eyes])


class Whole(Meeting):
    """The code, a phone that reads it and the answers, over a real line on this computer."""

    def start(self, **more):
        said, (r, w) = queue.Queue(), os.pipe()
        self.orders = os.fdopen(w, "w", buffering=1)
        codes = []
        real = meet.code
        p = mock.patch.object(meet, "code", lambda *a: codes.append(real(*a)) or codes[-1])
        p.start()
        self.addCleanup(p.stop)
        t = threading.Thread(
            target=meet.serve,
            args=(said.put, os.fdopen(r), lambda: ["127.0.0.1"], 0.05),
            kwargs={"asks": 0, **more},
            daemon=True,
        )
        t.start()
        self.addCleanup(lambda: (self.orders.close(), t.join(3)))
        return said, codes

    def scan(self, text, **more):
        """What Pairing.java does with the code."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        _, hosts, port, secret, _, _ = text.split(" ")
        secret = base64.urlsafe_b64decode(secret + "=")
        with socket.create_connection((hosts.split(",")[-1], int(port)), 3) as s:
            s.settimeout(3)
            theirs, mine = door.exact(s, 16), os.urandom(16)
            box = AESGCM(hmac.new(secret, b"athena line" + theirs + mine, hashlib.sha256).digest())
            c = box.encrypt(
                struct.pack(">IQ", 0, 0), b"\0" + json.dumps(self.asks(**more)).encode(), None
            )
            s.sendall(mine + struct.pack(">I", len(c)) + c)
            (n,) = struct.unpack(">I", door.exact(s, 4))
            return json.loads(box.decrypt(struct.pack(">IQ", 1, 0), door.exact(s, n), None)[1:])

    def until(self, said, t):
        end = time.time() + 6
        while time.time() < end:
            m = said.get(timeout=6)
            if m["t"] == t:
                return m
        self.fail(t)

    def test_from_code_to_ready(self):
        said, codes = self.start()
        self.until(said, "code")
        with socket.create_connection(("127.0.0.1", int(codes[-1].split(" ")[2]))) as s:
            door.exact(s, 16)
            s.sendall(b"x" * 16 + struct.pack(">I", 40) + b"y" * 40)
            self.assertEqual(s.recv(9), b"")  # a stranger hears nothing
        a = self.scan(codes[-1])
        self.assertEqual(a["t"], "paired")
        self.assertEqual(self.until(said, "met")["name"], "Pixel")
        self.assertNotIn("mistake", self.config())
        with self.assertRaises(OSError):
            self.scan(codes[-1])  # the code is used up

    def test_a_code_ends_after_its_time(self):
        said, codes = self.start(life=1.5)
        self.until(said, "code")
        old = codes[-1]
        self.until(said, "code")
        with self.assertRaises(OSError):
            self.scan(old)
        self.assertEqual(self.scan(codes[-1])["t"], "paired")

    def test_a_code_ends_after_a_few_wrong_tries(self):
        said, codes = self.start()
        self.until(said, "code")
        right = codes[-1]
        bad = right.split(" ")
        bad[3] = base64.urlsafe_b64encode(b"x" * 32).decode().rstrip("=")
        for _ in range(meet.TRIES):
            with self.assertRaises(OSError):
                self.scan(" ".join(bad))
        self.until(said, "code")
        with self.assertRaises(OSError):
            self.scan(right)
        self.assertEqual(self.scan(codes[-1])["t"], "paired")

    def test_no_secret_in_what_it_prints(self):
        from athena import mates

        with (
            mock.patch.object(mates, "ALONE", True),
            contextlib.redirect_stderr(io.StringIO()) as e,
        ):
            said, codes = self.start()
            m = self.until(said, "code")
            with self.assertRaises(OSError):
                self.scan(codes[-1].replace(codes[-1].split(" ")[3], "x" * 43))
            self.orders.write(f"join {m['type'][:-1]}\n")
            why = self.until(said, "not")["why"]
            self.scan(codes[-1])
            self.until(said, "met")
        for secret in (m["type"][:9], *(c.split(" ")[3] for c in codes), door.note()["key"]):
            self.assertNotIn(secret, e.getvalue() + why)

    # the phone shows its code, and the laptop reads it

    def phone(self, kind="phone", typed=False, id_="d4" * 8, old=False):
        """What Pairing.java does while its code is on the screen. Returns (the code, what it
        learned)."""
        srv = socket.create_server(("127.0.0.1", 0))
        port, secret, got = srv.getsockname()[1], os.urandom(32), {}
        if typed:
            b = socket.inet_aton("127.0.0.1") + struct.pack(">H", port) + os.urandom(8)
            n = int.from_bytes(b + hashlib.sha256(b"athena phone code" + b).digest()[:1], "big")
            text = "".join(mates.LETTERS[n >> 5 * i & 31] for i in reversed(range(24)))
            secret = hashlib.pbkdf2_hmac("sha256", text.encode(), b"athena phone code", 100_000)
        else:
            text = f"ATHENA1 {kind},127.0.0.1 {port} {base64.urlsafe_b64encode(secret).decode().rstrip('=')} {id_} S26"

        def answers():
            with srv, srv.accept()[0] as c:
                c.settimeout(5)
                _, w, asks = mates.heard(c, [secret])
                got["asks"] = asks
                if old:
                    return
                w.say(t="phone", pair=id_, name="S26", line=40555)
                got["said"] = w.hear()
                w.say(t="ready")

        t = threading.Thread(target=self.quiet, args=(answers,), daemon=True)
        t.start()
        self.addCleanup(t.join, 3)
        return text, got

    def alone(self):
        p = mock.patch.object(mates, "ALONE", True)
        p.start()
        self.addCleanup(p.stop)

    def test_the_laptop_reads_a_phones_code(self):
        self.alone()
        for typed in (False, True):
            with self.subTest(typed=typed):
                text, got = self.phone(typed=typed)
                e = meet.connect(text)
                self.assertEqual((e["t"], e["name"]), ("met", "S26"))
                self.assertEqual(got["asks"]["laptop"], mates.name())
                self.assertEqual(got["said"]["door"]["key"], door.note()["key"])
        text, got = self.phone(id_="e5" * 8)  # and one more beside it
        self.assertEqual(meet.connect(text)["now"], "S26")
        self.assertEqual(got["said"]["door"]["key"], others.all_()[0]["key"])

    def test_the_letters_a_phone_makes(self):
        """The same numbers stand in PhonesTest.java."""
        text = "R2M021WW840G40R40M30E22R"
        hosts, port, key = mates.read(text)
        self.assertEqual((hosts, port, mates.kind(text)), (["192.168.1.7"], 40001, "phone"))
        self.assertEqual(
            key.hex(), "6d621b931d193395ed86a52b43c6b2e1d3cc377297aa97f8c2d1e6b369b9826c"
        )

    def test_an_older_phone_says_nothing(self):
        self.alone()
        text, _ = self.phone(old=True)
        with self.assertRaises(mates.No) as e:
            meet.connect(text)
        self.assertIn("update Athena there", str(e.exception))
        self.assertIsNone(others.main())

    def test_a_computer_with_an_older_athena(self):
        """Its picture doesn't say what it is, so it is asked as a phone first and then as one."""
        self.alone()
        text, _ = self.phone(kind="10.0.0.1", old=True)
        self.assertEqual(mates.kind(text), "")
        with mock.patch.object(mates, "join", return_value={"name": "Shelf", "port": 5001}) as join:
            self.assertEqual(mates.read(text)[1], int(text.split(" ")[2]))
            # an old computer hangs up on a phone's question without an answer
            self.assertEqual(meet.connect(text.replace("10.0.0.1,", ""))["name"], "Shelf")
        join.assert_called_once()

    def test_what_is_said_about_other_codes(self):
        for text, words in (
            ("WIFI:T:ADB;S:x;P:y;;", "Wi-Fi"),
            ("http://192.168.1.4:9000/#abc", "iPhone"),
            ("ATHENA2 laptop,10.0.0.2", "newer"),
            ("ATHENA1 10.0.0.2 4", "isn't whole"),
            ("ABCD-EFGH", "whole code"),
            ("8901234567890|x", "isn't a code from Athena"),
        ):
            with self.subTest(text), self.assertRaises(mates.No) as e:
                meet.connect(text)
            self.assertIn(words, str(e.exception))

    def test_with_the_camera(self):
        """Pictures as a camera gives them: first nothing, then another code, then the right one."""
        import cv2, numpy as np

        self.alone()
        text, _ = self.phone()

        def seen(t):
            im = np.full((480, 640, 3), 90, np.uint8)
            if t:
                q = cv2.imdecode(np.frombuffer(meet.drawn(t), np.uint8), 1)
                q = cv2.resize(q, (400, 400), interpolation=cv2.INTER_AREA)
                im[40:440, 120:520] = q
            return im

        class Camera:
            shows, gone = [seen(""), seen("https://example.com"), seen(text)], False

            def read(self):
                return True, self.shows.pop(0) if len(self.shows) > 1 else self.shows[0]

            def release(self):
                Camera.gone = True

        said, _ = self.start(camera=lambda cv2: Camera())
        self.orders.write("look\n")
        self.assertIn("web address", self.until(said, "not")["why"])
        self.until(said, "read")
        self.assertEqual(self.until(said, "met")["name"], "S26")
        self.assertTrue(Camera.gone)

    def test_who_is_there(self):
        meet.greet(self.asks(), b"s" * 32, "127.0.0.1")
        srv = socket.create_server(("127.0.0.1", 0))
        key = bytes.fromhex(door.note()["key"])

        def phone():
            with srv, srv.accept()[0] as c:
                mates.heard(c, [key])[1].say(t="awake", ok=False)

        threading.Thread(target=phone, daemon=True).start()
        door.LINE.write_text(str(srv.getsockname()[1]))
        others.keep(
            {"id": "b2" * 8, "name": "Nokia", "key": "cd" * 32, "line": 1, "at": "127.0.0.1"}
        )
        self.assertEqual(meet.states(), {"a1" * 8: True, "b2" * 8: False})


class First(unittest.TestCase):
    def test_the_code_comes_by_itself_only_without_a_phone(self):
        """An update must not open the window for somebody whose phone is paired already, whichever
        way that was noted."""
        import subprocess, tempfile, time
        from pathlib import Path

        text = (Path(__file__).resolve().parents[1] / "install.sh").read_text()
        i = text.index("# the first time, the code")
        part = text[i : text.index("\nfi\n", i) + 4]

        def opens(where=None, what=""):
            with tempfile.TemporaryDirectory() as d:
                d = Path(d)
                (d / "athena").write_text(
                    "import pathlib; pathlib.Path(__file__).with_name('came').write_text('x')"
                )
                if where:
                    (d / where).parent.mkdir(parents=True, exist_ok=True)
                    (d / where).write_text(what)
                subprocess.run(
                    ["sh", "-c", f"here={d}; settings={d}/set\n" + part],
                    env={"HOME": str(d), "PATH": "/usr/bin:/bin", "DISPLAY": ":none"},
                    check=True,
                )
                end = time.time() + (0.6 if where else 5)
                while time.time() < end and not (d / "came").exists():
                    time.sleep(0.02)
                return (d / "came").exists()

        self.assertTrue(opens())
        for w in (
            ("set/door.json", '{"phone": "ab12"}'),
            ("set/config.json", '{\n "phone": "ab12"\n}'),
            (".cache/grab-throw/phone-line", "40123"),
        ):
            self.assertFalse(opens(*w), w[0])


if __name__ == "__main__":
    unittest.main()
