import json, os, socket, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
from athena import door, heal, ready


class Heal(unittest.TestCase):
    def test_one_fault_hides_no_other(self):
        """Every device is looked at, also when one check breaks."""

        def bad():
            raise RuntimeError("x")

        with (
            mock.patch.object(
                heal,
                "DEVICES",
                (
                    ("laptop", (bad, lambda: (heal.OK, "a"))),
                    ("camera", (lambda: None,)),
                    ("phone", (lambda: iter([(heal.FIXED, "b"), (heal.YOU, "c")]),)),
                ),
            ),
            mock.patch("sys.stderr"),
        ):
            self.assertEqual(
                sorted(w for _, _, w in heal.check()),
                ["Couldn't check everything on the laptop", "a", "b", "c"],
            )

    def test_frozen_webcam(self):
        """Only a webcam that is on and stands still is started again; one that stays frozen is
        switched off."""

        def play(on, pictures):
            did, pictures = [], list(pictures)
            with (
                mock.patch.object(heal.own, "CAMERA", ""),
                mock.patch.object(heal, "unit", lambda n: on),
                mock.patch.object(heal, "picture", lambda: pictures.pop(0)),
                mock.patch.object(
                    heal,
                    "run",
                    lambda *a, **k: did.append(a[2] if a[0] == "systemctl" else "start"),
                ),
                mock.patch.object(heal, "redmi"),
                mock.patch.object(ready, "link_redmi", lambda: True),
            ):
                return heal.frozen(), did

        self.assertEqual(play(False, []), (None, []))
        self.assertEqual(play(True, [True]), (None, []))
        self.assertEqual(play(True, [False, True]), (None, []))
        self.assertEqual(play(True, [False, False, True]), (True, ["stop", "start"]))
        self.assertEqual(play(True, [False, False, False]), (False, ["stop", "start", "stop"]))

    def test_stuck_throw(self):
        """A throw that is still young is never ended, nor another program that got its number."""
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(heal, "RUN", Path(d)),
            mock.patch.object(heal.os, "kill") as kill,
        ):
            self.assertEqual(heal.stuck()[0], heal.OK)
            (Path(d) / "lock").write_text(str(os.getpid()))
            os.utime(Path(d) / "lock", (1, 1))
            self.assertEqual(heal.stuck()[0], heal.OK)
            kill.assert_not_called()

    def test_the_port_is_held_again(self):
        """systemd refuses it while the service still runs, so that has to end first."""
        up, did = {"athena-door.service"}, []

        def systemctl(*a, **k):
            what, names = a[2], a[3:]
            did.append(what)
            if what == "stop":
                up.difference_update(names)
            elif names[0].replace(".socket", ".service") not in up:
                up.add(names[0])

        with (
            mock.patch.object(heal, "run", systemctl),
            mock.patch.object(heal, "there", lambda n: n.startswith("athena-door")),
            mock.patch.object(heal, "unit", lambda n: n in up),
        ):
            self.assertEqual(heal.services()[0], heal.FIXED)
        self.assertEqual((did, up), (["stop", "start"], {"athena-door.socket"}))

    def test_dead_socket_is_cleared(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "chrome-1.sock"
            s = socket.socket(socket.AF_UNIX)
            s.bind(str(p))
            s.listen(1)
            self.assertTrue(heal.alive(p))
            s.close()
            self.assertFalse(heal.alive(p))
            self.assertFalse(p.exists())

    def test_button_on_the_phone(self):
        """The door passes each thing on and ends; somebody without the key gets nothing."""
        import hashlib, hmac, struct
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        key = os.urandom(32)
        said = [
            {"t": "step", "device": "camera", "state": "fixed", "text": "x"},
            {"t": "done", "whole": True},
        ]

        def ask(k):
            a, b = socket.socketpair()
            a.settimeout(3)

            def serve():
                try:
                    door.visit(b, key, None)
                except Exception:
                    pass

            with mock.patch.object(door, "look", lambda: iter(said)):
                t = threading.Thread(target=serve)
                t.start()
                theirs, mine = door.exact(a, 16), os.urandom(16)
                box = AESGCM(hmac.new(k, b"athena door" + theirs + mine, hashlib.sha256).digest())
                c = box.encrypt(struct.pack(">IQ", 1, 0), b"\0" + b'{"t":"check"}', None)
                a.sendall(mine + struct.pack(">I", len(c)) + c)
                got = []
                try:
                    while True:
                        got.append(
                            json.loads(
                                box.decrypt(
                                    struct.pack(">IQ", 0, len(got)),
                                    door.exact(a, struct.unpack(">I", door.exact(a, 4))[0]),
                                    None,
                                )[1:]
                            )
                        )
                except OSError:
                    pass
                t.join(3)
                a.close()
                return got

        self.assertEqual(ask(key), said)
        self.assertEqual(ask(os.urandom(32)), [])


class Line(unittest.TestCase):
    def test_a_wrong_port_is_found_again(self):
        """Only the port that answers with the phone's key is kept; when none does, the old one
        stays."""
        import tempfile
        from athena import door, redmi

        async def ports(ip, r):
            return [40003, 40001, 40002]

        with tempfile.TemporaryDirectory() as d:
            line = Path(d) / "line"
            line.write_text("45925")
            for real in ("40002", None):
                with (
                    mock.patch.object(door, "LINE", line),
                    mock.patch.object(redmi, "open_ports", ports),
                    mock.patch.object(
                        door,
                        "health",
                        lambda ip: [("ok", "ready")] if line.read_text() == real else None,
                    ),
                ):
                    self.assertEqual(bool(door.find("10.0.0.7")), bool(real))
                    self.assertEqual(line.read_text(), real or "40002")
