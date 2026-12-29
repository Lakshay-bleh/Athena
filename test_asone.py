import json, os, socket, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
import asone, door


class Near(unittest.TestCase):
    """The laptop's side, with a door of its own and no real phone, speaker or message."""
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.dir = Path(d.name)
        note = self.dir / "door.json"; note.write_text(json.dumps({"key": "ab" * 32, "port": 1}))
        for o, k, v in ((door, "NOTE", note), (door, "LINE", self.dir / "line"), (door, "RUN", self.dir), (asone, "AT", self.dir / "at")):
            p = mock.patch.object(o, k, v); p.start(); self.addCleanup(p.stop)

    def knock(self, question, key="ab" * 32):
        """What the phone does at the door."""
        import hashlib, hmac, struct
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        a, b = socket.socketpair(); a.settimeout(5)
        t = threading.Thread(target=lambda: self.visit(b), daemon=True); t.start()
        theirs, mine = door.exact(a, 16), os.urandom(16)
        box = AESGCM(hmac.new(bytes.fromhex(key), b"athena door" + theirs + mine, hashlib.sha256).digest())
        c = box.encrypt(struct.pack(">IQ", 1, 0), b"\0" + json.dumps(question).encode(), None)
        a.sendall(mine + struct.pack(">I", len(c)) + c)
        try: n, = struct.unpack(">I", door.exact(a, 4)); return json.loads(box.decrypt(struct.pack(">IQ", 0, 0), door.exact(a, n), None)[1:])
        finally: a.close(); t.join(5)

    def visit(self, c):
        try: door.visit(c, bytes.fromhex("ab" * 32), None)
        except Exception: pass


class Finding(Near):
    def phone(self, answer, late=0):
        """A phone on the other end of the line, as Line.java answers."""
        import hashlib, hmac, struct
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        srv = socket.create_server(("127.0.0.1", 0)); self.addCleanup(srv.close); door.LINE.write_text(str(srv.getsockname()[1])); heard = []
        def serve():
            for n in range(3):
                try: c, _ = srv.accept()
                except OSError: return
                with c:
                    if n < late: continue
                    mine = os.urandom(16); c.sendall(mine); theirs = door.exact(c, 16)
                    box = AESGCM(hmac.new(bytes.fromhex("ab" * 32), b"athena line" + mine + theirs, hashlib.sha256).digest())
                    size, = struct.unpack(">I", door.exact(c, 4)); heard.append(json.loads(box.decrypt(struct.pack(">IQ", 0, 0), door.exact(c, size), None)[1:]))
                    a = box.encrypt(struct.pack(">IQ", 1, 0), b"\0" + json.dumps(answer).encode(), None); c.sendall(struct.pack(">I", len(a)) + a)
        threading.Thread(target=serve, daemon=True).start(); return heard

    def test_the_phone_rings(self):
        """Also when its Wi-Fi naps at first, and at the address it last came from."""
        heard, said = self.phone({"t": "ringing"}, late=2), []
        asone.here("127.0.0.1")
        with mock.patch.object(asone.phone, "address", lambda: None), mock.patch.object(asone, "say", lambda text, *b, **k: said.append(text) or "Stop"):
            self.assertEqual(asone.ask({"ask": "ring"}, 5), {"t": "ringing"})
        self.assertEqual(heard, [{"ask": "ring"}])

    def test_what_it_says(self):
        for answer, words, code in ((None, "didn't answer", 1), ({"t": "talking"}, "in a call", 1), ({"t": "?"}, "Update", 1), ({"t": "ringing"}, "Touch it", 0)):
            asked, said = [], []
            with mock.patch.object(asone, "ask", lambda q, *a: asked.append(q["ask"]) or answer), mock.patch.object(asone, "say", lambda text, *b, **k: said.append(text) or "Stop"):
                self.assertEqual(asone.find(), code)
            self.assertIn(words, said[0]); self.assertEqual(asked, ["ring", "hush"] if code == 0 else ["ring"])

    def test_nobody_there(self):
        with mock.patch.object(asone.phone, "address", lambda: None): self.assertIsNone(asone.ask({"ask": "ring"}, 0))


class Ringing(Near):
    SINKS = [{"name": "bluez_output.1", "ports": [{"name": "headset-speaker"}], "volume": {"mono": {"value": 9}}},
             {"name": "alsa_output.pci", "ports": [{"name": "[Out] Speaker"}, {"name": "[Out] Headphones"}], "active_port": "[Out] Headphones", "mute": True, "volume": {"front-left": {"value": 13107}, "front-right": {"value": 13100}}}]

    def setUp(self):
        """Small programs stand in for the real ones, so nothing is heard."""
        super().setUp(); bin_ = self.dir / "bin"; bin_.mkdir(); self.did = self.dir / "did"
        for name, body in (("pactl", f'[ "$1" = -f ] && exec cat {self.dir}/sinks; echo "$@" >> {self.did}'), ("pw-play", f'echo "play $2" >> {self.did}; exec sleep 1'), ("gdbus", f'echo "(uint64 $(cat {self.dir}/idle),)"')):
            f = bin_ / name; f.write_text(f"#!/bin/sh\n{body}\n"); f.chmod(0o755)
        (self.dir / "sinks").write_text(json.dumps(self.SINKS)); (self.dir / "idle").write_text("900000")
        p = mock.patch.dict(os.environ, {"PATH": f"{bin_}:{os.environ['PATH']}", "XDG_RUNTIME_DIR": str(self.dir)}); p.start(); self.addCleanup(p.stop)
        (self.dir / "grab-throw").mkdir(); mock.patch.object(door, "RUN", self.dir / "grab-throw").start()   # taken back with the one above

    def until(self, what, patience=8):
        end = time.time() + patience
        while time.time() < end:
            if what(): return True
            time.sleep(.05)
        return False

    AFTER = ["set-sink-volume alsa_output.pci 13107", "set-sink-mute alsa_output.pci 1", "set-sink-port alsa_output.pci [Out] Headphones"]

    def test_rings_until_touched(self):
        """Loud on its own speaker, though the sound was off and went to the headphones; afterwards all as it was."""
        self.assertTrue(self.knock({"t": "ring"})["ringing"])
        self.assertTrue(self.until(lambda: self.did.exists() and "play" in self.did.read_text()))
        self.assertTrue(self.until(asone.ringing)); (self.dir / "idle").write_text("20")
        self.assertTrue(self.until(lambda: not asone.ringing())); did = self.did.read_text().splitlines()
        self.assertEqual(did[:4], ["set-sink-port alsa_output.pci [Out] Speaker", "set-sink-mute alsa_output.pci 0", "set-sink-volume alsa_output.pci 100%", "play alsa_output.pci"])
        self.assertEqual(did[-3:], self.AFTER)

    def test_the_phone_ends_it(self):
        self.knock({"t": "ring"}); self.assertTrue(self.until(asone.ringing)); self.assertTrue(self.until(lambda: self.did.exists() and "play" in self.did.read_text()))
        self.assertFalse(self.knock({"t": "hush"})["ringing"]); self.assertTrue(self.until(lambda: not asone.ringing())); self.assertEqual(self.did.read_text().splitlines()[-3:], self.AFTER)
        self.assertTrue(self.knock({"t": "hush"})["ok"])   # said twice

    def test_a_stranger_hears_nothing(self):
        with self.assertRaises(OSError): self.knock({"t": "ring"}, key="cd" * 32)
        self.assertIsNone(asone.ringing())


if __name__ == "__main__": unittest.main()
