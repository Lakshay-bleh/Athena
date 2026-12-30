import base64, hashlib, hmac, io, json, os, queue, socket, struct, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
import asone, door, meet, own


class Meeting(unittest.TestCase):
    """The laptop's side with files of its own. No phone, no KDE Connect, no systemd."""
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.dir = Path(d.name); (self.dir / "units").mkdir(); (self.dir / "units/athena-door.socket").touch()
        self.conf = self.dir / "config.json"; self.sys = []; self.kde = {}
        for o, k, v in ((door, "NOTE", self.dir / "door.json"), (door, "LINE", self.dir / "line"), (door, "UNITS", self.dir / "units"), (asone, "AT", self.dir / "at"), (door.subprocess, "run", lambda cmd, **k: self.sys.append(cmd)), (meet, "bus", self.bus)):
            p = mock.patch.object(o, k, v); p.start(); self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ, {"ATHENA_CONFIG": str(self.conf)}); p.start(); self.addCleanup(p.stop)

    def bus(self, path, method, *a):
        """KDE Connect, as gdbus prints it."""
        if method.endswith("requestPairing"): self.kde[path.rsplit("/", 1)[1]][1] = "paired"; return "()"
        if self.kde is None: return ""
        seen, paired = (x == "true" for x in a); l = {i: n for i, (n, how) in self.kde.items() if (not paired or how == "paired")}
        return f"({l},)\n" if l else "(@a{ss} {},)\n"

    def config(self): return json.loads(self.conf.read_text())
    def asks(self, id_="a1" * 8, name="Pixel", **more): return {"pair": id_, "name": name, "line": 40123, **more}

    def test_the_first_phone(self):
        a, e = meet.greet(self.asks(), b"s" * 32, "192.168.1.7")
        self.assertEqual((a["t"], e["name"]), ("paired", "Pixel")); self.assertRegex(a["door"]["key"], "^[0-9a-f]{64}$")
        self.assertEqual((door.LINE.read_text(), asone.AT.read_text(), self.config()), ("40123", "192.168.1.7", {"phone_name": "Pixel"}))
        self.assertEqual(door.NOTE.stat().st_mode & 0o777, 0o600)

    def test_again_changes_nothing(self):
        """The key stays, and so do the settings and a name somebody typed."""
        first, _ = meet.greet(self.asks(), b"s" * 32, "192.168.1.7"); self.conf.write_text(json.dumps({"phone": "k1", "phone_name": "the Pixel", "camera": "/dev/video0"})); self.sys.clear()
        again, e = meet.greet(self.asks(), b"t" * 32, "192.168.1.9")
        self.assertEqual((again, e["t"]), (first, "met")); self.assertEqual(self.config(), {"phone": "k1", "phone_name": "the Pixel", "camera": "/dev/video0"}); self.assertEqual(self.sys, [])

    def test_known_from_a_throw(self):
        """A phone that learned the key before there was a code proves it with that key."""
        door.keep(key="cd" * 32, port=5000); door.LINE.write_text("40123")
        a, e = meet.greet(self.asks(again=meet.proof(b"s" * 32)), b"s" * 32, "10.0.0.2"); self.assertEqual((e["t"], a["door"]["key"]), ("met", "cd" * 32))

    def test_another_phone_has_to_be_chosen(self):
        first, _ = meet.greet(self.asks(), b"s" * 32, "192.168.1.7"); asone.settle(phone="k1"); before = door.NOTE.read_text(), door.LINE.read_text(), self.conf.read_text()
        a, e = meet.greet(self.asks("b2" * 8, "Nokia"), b"s" * 32, "192.168.1.8")
        self.assertEqual(e, {"t": "other", "name": "Nokia", "now": "Pixel"}); self.assertNotIn("door", a); self.assertEqual((door.NOTE.read_text(), door.LINE.read_text(), self.conf.read_text()), before)
        a, e = meet.greet(self.asks("b2" * 8, "Nokia"), b"s" * 32, "192.168.1.8", replace=True)
        self.assertEqual((e["t"], self.config()), ("met", {"phone_name": "Nokia"})); self.assertNotEqual(a["door"]["key"], first["door"]["key"]); self.assertEqual(a["door"]["port"], first["door"]["port"])
        self.assertIn(["systemctl", "--user", "stop", "athena-door.service"], self.sys)
        self.assertEqual(meet.greet(self.asks(), b"s" * 32, "192.168.1.7")[1]["t"], "other")   # the old one is outside now

    def test_no_nonsense(self):
        for a in ({}, self.asks("xyz"), {**self.asks(), "line": 80}, {**self.asks(), "line": "40123"}):
            with self.assertRaises(ValueError): meet.greet(a, b"s" * 32, "10.0.0.2")
        self.assertFalse(door.NOTE.exists()); self.assertEqual(meet.greet(self.asks(name="\n A\u202e  B" + "x" * 90), b"s" * 32, "10.0.0.2")[1]["name"][:4], "A Bx")

    def test_a_mistake_in_the_settings_stays(self):
        self.conf.write_text("{oops"); self.assertEqual(meet.greet(self.asks(), b"s" * 32, "10.0.0.2")[1]["t"], "met"); self.assertEqual(self.conf.read_text(), "{oops")
        self.kde = {"k1": ["Pixel", "paired"]}; self.assertEqual(meet.link("Pixel")["state"], "mistake")

    def test_kde_is_recognised(self):
        self.kde = None; self.assertEqual(meet.link("Pixel"), {"state": "none"})
        self.kde = {}; self.assertEqual(meet.link("Pixel")["state"], "wait")
        self.kde = {"k1": ["Pixel", "new"], "k2": ["Tab", "paired"]}; self.assertEqual(meet.link("Pixel"), {"state": "pair", "id": "k1"})
        meet.ask_pair("k1"); self.assertFalse(meet.linked()); self.assertEqual(meet.link("pixel "), {"state": "ready"}); self.assertEqual(self.config()["phone"], "k1"); self.assertTrue(meet.linked())
        self.assertEqual(meet.link("Another name"), {"state": "ready"})   # the choice that is there stays

    def test_kde_never_guesses(self):
        self.kde = {"k2": ["Tab", "paired"], "k3": ["Pixel", "paired"], "k4": ["Pixel", "paired"]}; self.assertEqual(meet.link("Pixel")["state"], "which"); self.assertFalse(self.conf.exists())
        meet.ask_pair("../x"); self.assertFalse(any(h == "x" for h in self.kde))

    def test_addresses(self):
        out = [{"ifname": n, "addr_info": [{"local": a}]} for n, a in (("docker0", "172.17.0.1"), ("eth0", "192.168.7.3"), ("wlan0", "192.168.1.4"), ("lo", "127.0.0.1"), ("ppp0", "81.2.3.4"))]
        with mock.patch.object(asone, "run", lambda *a: "default via 192.168.1.1 dev wlan0 proto dhcp\n" if "route" in a else json.dumps(out)): self.assertEqual(meet.hosts(), ["192.168.1.4", "192.168.7.3"])

    def test_the_code_is_what_the_phone_reads(self):
        import cv2, numpy as np
        text = meet.code(["192.168.1.4", "10.0.0.2"], 40000, bytes(range(32))); a = text.split(" ")
        self.assertEqual((len(a), a[0], a[1], a[2]), (6, "ATHENA1", "192.168.1.4,10.0.0.2", "40000")); self.assertRegex(a[4], "^[0-9a-f]{16}$"); self.assertEqual(base64.urlsafe_b64decode(a[3] + "="), bytes(range(32)))
        im = cv2.imdecode(np.frombuffer(meet.drawn(text), np.uint8), 0); self.assertEqual(cv2.QRCodeDetector().detectAndDecode(im)[0], text)


class Whole(Meeting):
    """The code, a phone that reads it and the answers, over a real line on this computer."""
    def start(self):
        said, (r, w) = queue.Queue(), os.pipe(); self.orders = os.fdopen(w, "w", buffering=1); codes = []
        real = meet.code; p = mock.patch.object(meet, "code", lambda *a: codes.append(real(*a)) or codes[-1]); p.start(); self.addCleanup(p.stop)
        t = threading.Thread(target=meet.serve, args=(said.put, os.fdopen(r), lambda: ["127.0.0.1"], .05), daemon=True); t.start(); self.addCleanup(lambda: (self.orders.close(), t.join(3)))
        return said, codes

    def scan(self, text, **more):
        """What Pairing.java does with the code."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        _, hosts, port, secret, _, _ = text.split(" "); secret = base64.urlsafe_b64decode(secret + "=")
        with socket.create_connection((hosts, int(port)), 3) as s:
            s.settimeout(3); theirs, mine = door.exact(s, 16), os.urandom(16); box = AESGCM(hmac.new(secret, b"athena line" + theirs + mine, hashlib.sha256).digest())
            c = box.encrypt(struct.pack(">IQ", 0, 0), b"\0" + json.dumps(self.asks(**more)).encode(), None); s.sendall(mine + struct.pack(">I", len(c)) + c)
            n, = struct.unpack(">I", door.exact(s, 4)); return json.loads(box.decrypt(struct.pack(">IQ", 1, 0), door.exact(s, n), None)[1:])

    def until(self, said, t, state=None):
        end = time.time() + 6
        while time.time() < end:
            m = said.get(timeout=6)
            if m["t"] == t and (state is None or m.get("state") == state): return m
        self.fail(t)

    def test_from_code_to_ready(self):
        self.kde = {"k1": ["Pixel", "new"]}; said, codes = self.start(); self.until(said, "code")
        with socket.create_connection(("127.0.0.1", int(codes[-1].split(" ")[2]))) as s: door.exact(s, 16); s.sendall(b"x" * 16 + struct.pack(">I", 40) + b"y" * 40); self.assertEqual(s.recv(9), b"")   # a stranger hears nothing
        a = self.scan(codes[-1]); self.assertEqual(a["t"], "paired"); self.assertEqual(self.until(said, "met")["name"], "Pixel"); self.until(said, "kde", "pair"); self.orders.write("pair k1\n"); self.until(said, "kde", "ready")
        with self.assertRaises(OSError): self.scan(codes[-1])   # the code is used up

    def test_another_phone(self):
        meet.greet(self.asks("c3" * 8, "Old"), b"s" * 32, "10.0.0.2"); said, codes = self.start(); self.until(said, "code")
        self.assertIn("Old", self.scan(codes[-1])["why"]); self.assertEqual(self.until(said, "other")["now"], "Old"); self.orders.write("replace\n"); n = len(codes); self.until(said, "code")
        end = time.time() + 5; last = {}
        while time.time() < end and last.get("t") != "paired":
            time.sleep(.2)
            try: last = self.scan(codes[-1])
            except OSError: pass
        self.assertEqual(last["t"], "paired")


class First(unittest.TestCase):
    def test_the_code_comes_by_itself_only_without_a_phone(self):
        """An update must not open the window for somebody whose phone is paired already, whichever way that was noted."""
        import subprocess, tempfile, time
        from pathlib import Path
        text = (Path(__file__).resolve().parent / "install.sh").read_text(); i = text.index("# the first time, the code"); part = text[i:text.index("\nfi\n", i) + 4]
        def opens(where=None, what=""):
            with tempfile.TemporaryDirectory() as d:
                d = Path(d); (d / "meet.py").write_text("import pathlib; pathlib.Path(__file__).with_name('came').write_text('x')")
                if where: (d / where).parent.mkdir(parents=True, exist_ok=True); (d / where).write_text(what)
                subprocess.run(["sh", "-c", f"here={d}; settings={d}/set\n" + part], env={"HOME": str(d), "PATH": "/usr/bin:/bin", "DISPLAY": ":none"}, check=True)
                end = time.time() + (.6 if where else 5)
                while time.time() < end and not (d / "came").exists(): time.sleep(.02)
                return (d / "came").exists()
        self.assertTrue(opens())
        for w in (("set/door.json", '{"phone": "ab12"}'), ("set/config.json", '{\n "phone": "ab12"\n}'), (".cache/grab-throw/phone-line", "40123")): self.assertFalse(opens(*w), w[0])

if __name__ == "__main__": unittest.main()
