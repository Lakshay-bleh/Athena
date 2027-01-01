"""Finding the phone in other networks. All addresses are made up, and the phone is a stand-in on
this computer; nothing real is asked."""

import hashlib, hmac, json, os, socket, struct, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
from athena import door, heal, phone, ready, where

os.environ["ATHENA_LANG"] = "en"  # the tests read what is said

KEY = "ab" * 32
HOME, HOTSPOT = (
    "2: wlan0    inet 192.168.1.5/24 brd 192.168.1.255 scope global wlan0",
    "2: wlan0    inet 10.42.0.1/24 brd 10.42.0.255 scope global wlan0",
)
DOCKER = "5: docker0    inet 172.17.0.1/16 brd 172.17.255.255 scope global docker0"


class App:
    """Line.java on a phone: answers whoever knows the key."""

    def __init__(self, key=KEY):
        self.key, self.srv = bytes.fromhex(key), socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        self.asked = 0
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            with c:
                try:
                    c.settimeout(2)
                    mine = os.urandom(16)
                    c.sendall(mine)
                    box = AESGCM(
                        hmac.new(
                            self.key, b"athena line" + mine + door.exact(c, 16), hashlib.sha256
                        ).digest()
                    )
                    q = json.loads(
                        box.decrypt(
                            struct.pack(">IQ", 0, 0),
                            door.exact(c, struct.unpack(">I", door.exact(c, 4))[0]),
                            None,
                        )[1:]
                    )
                    self.asked += q["ask"] == "awake"
                    a = box.encrypt(
                        struct.pack(">IQ", 1, 0), b"\0" + b'{"t":"awake","ok":false}', None
                    )
                    c.sendall(struct.pack(">I", len(a)) + a)  # locked, but there
                except Exception:
                    pass  # only knocked, or without the key


class Where(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        d = Path(box.name)
        self.net = {}
        self.shown = []
        (d / "door.json").write_text(json.dumps({"key": KEY, "port": 4000}))
        for p in (
            mock.patch.object(door, "NOTE", d / "door.json"),
            mock.patch.object(door, "LINE", d / "line"),
            mock.patch.object(where, "SEEN", d / "places"),
            mock.patch.object(where, "KNOCKED", d / "knocked"),
            mock.patch.object(
                where, "ip", lambda *a: self.net.get(a[1] if a[0] == "-o" else a[0], [])
            ),
            mock.patch.object(where, "shown", lambda: self.shown),
            mock.patch("builtins.print"),
        ):
            p.start()
            self.addCleanup(p.stop)

    def app(self, **k):
        a = App(**k)
        self.addCleanup(a.srv.close)
        return a

    def at(self, **places):
        """Leads made-up addresses to a stand-in; everywhere else nobody is."""
        real = socket.create_connection

        def to(a, *more):
            if a[0].replace(".", "_") in {k[1:] for k in places}:
                return real(("127.0.0.1", a[1]), *more)
            raise ConnectionRefusedError

        p = mock.patch.object(socket, "create_connection", to)
        p.start()
        self.addCleanup(p.stop)

    def test_networks(self):
        self.net = {
            "addr": [HOME, DOCKER, "9: tun0    inet 10.8.0.2/24 scope global tun0"],
            "route": [
                "default via 192.168.1.1 dev wlan0 proto dhcp",
                "default via 10.8.0.1 dev tun0",
                "default via 93.184.216.34 dev eth0",
            ],
            "neigh": ["192.168.1.9 lladdr 02:00:00:00:00:01 REACHABLE"],
        }
        self.assertEqual([n for n, _ in where.nets()], ["wlan0"])
        self.assertEqual(where.gates(), ["192.168.1.1"])
        self.assertEqual(where.guests(where.nets()), [], "strangers on somebody's Wi-Fi are asked")
        self.net["addr"] = [HOTSPOT]
        self.net["neigh"] = ["10.42.0.77 lladdr 02:00:00:00:00:01 STALE", "10.42.0.80  FAILED"]
        self.assertEqual(where.guests(where.nets()), ["10.42.0.77"])

    def test_on_the_phones_hotspot(self):
        a = self.app()
        door.LINE.write_text(str(a.port))
        self.net = {
            "addr": ["2: wlan0    inet 10.193.4.20/24 scope global wlan0"],
            "route": ["default via 10.193.4.1 dev wlan0"],
        }
        self.at(_10_193_4_1=1)
        self.assertEqual(where.phone(None), "10.193.4.1")
        self.assertEqual(where.before(), ["10.193.4.1"])
        self.assertEqual(where.SEEN.stat().st_mode & 0o777, 0o600)

    def test_on_the_laptops_hotspot(self):
        a = self.app()
        door.LINE.write_text(str(a.port))
        self.net = {"addr": [HOTSPOT], "neigh": ["10.42.0.77 lladdr 02:00:00:00:00:01 STALE"]}
        self.at(_10_42_0_77=1)
        self.assertEqual(where.phone(None), "10.42.0.77")

    def test_a_second_wifi(self):
        """There it announces itself, with a new port as well."""
        a = self.app()
        door.LINE.write_text("40001")
        self.net = {"addr": ["2: wlan0    inet 172.20.3.4/16 scope global wlan0"]}
        self.shown = [("172.20.9.9", a.port)]
        self.at(_172_20_9_9=1)
        self.assertEqual(where.phone(None), "172.20.9.9")
        self.assertEqual(where.line(), a.port)

    def test_the_old_link_leads_nowhere(self):
        """The phone has left its last address. It is where it was the time before."""
        a = self.app()
        door.LINE.write_text(str(a.port))
        where.SEEN.write_text('["192.168.1.30", "192.168.1.9", "10.1.1.1"]')
        self.net = {"addr": [HOME]}
        self.at(_192_168_1_9=1)
        self.assertEqual(where.phone("192.168.1.30"), "192.168.1.9")
        self.assertEqual(where.before()[0], "192.168.1.9")

    def test_the_usual_case_asks_nobody(self):
        a = self.app()
        door.LINE.write_text(str(a.port))
        self.at(_192_168_1_9=1)
        with mock.patch.object(where, "find") as find:
            self.assertEqual(where.phone("192.168.1.9"), "192.168.1.9")
            door.LINE.unlink()
            self.assertEqual(where.phone("192.168.1.9"), "192.168.1.9")
            find.assert_not_called()

    def test_somebody_elses_phone(self):
        """Only the key counts. Whoever else answers is not taken for the phone, and nothing is
        noted."""
        a = self.app(key="cd" * 32)
        door.LINE.write_text(str(a.port))
        self.net = {"addr": [HOME], "route": ["default via 192.168.1.1 dev wlan0"]}
        self.shown = [("192.168.1.44", a.port)]
        self.at(_192_168_1_1=1, _192_168_1_44=1)
        self.assertIsNone(where.phone(None))
        self.assertEqual(where.phone("192.168.1.30"), "192.168.1.30")
        self.assertEqual((where.before(), a.asked), ([], 0))

    def test_nobody_there(self):
        """It gives up soon, also when a place swallows everything, and at once without a door."""
        self.net = {"route": ["default via 192.168.1.1 dev wlan0"]}
        door.LINE.write_text("40001")
        t = time.time()
        with mock.patch.object(door, "ask", lambda *a, **k: time.sleep(9)):
            self.assertIsNone(where.find(0.4))
        self.assertLess(time.time() - t, 1)
        door.NOTE.unlink()
        with mock.patch.object(where, "nets") as nets:
            self.assertIsNone(where.find())
            nets.assert_not_called()

    def test_broken_notes(self):
        for text in ("", "{}", "7", "[null]", '["10.0.0.300"]'):
            where.SEEN.write_text(text)
            self.assertEqual(where.before(), [])
        where.KNOCKED.write_text("192.168.1.9")
        where.SEEN.write_text('["10.1.1.1", "192.168.1.9"]')
        self.assertEqual(where.before(), ["192.168.1.9", "10.1.1.1"])

    def test_the_check_away_from_home(self):
        """Being somewhere else is no fault any more; only a phone that answers nowhere is one, and
        one that was never set up."""
        # other tests switch the real one off
        with (
            mock.patch.object(heal.own, "HOME", "192.168.1."),
            mock.patch.object(ready, "home", lambda: False),
            mock.patch.object(where, "find", lambda *a: self.found),
            mock.patch.object(
                phone, "address", lambda: where.phone(next(iter(where.before()), None))
            ),
        ):
            self.found = None
            self.assertEqual(heal.link()[0], heal.YOU)
            self.assertIn("Connect a device", heal.link()[1])
            a = self.app()
            door.LINE.write_text(str(a.port))
            self.assertIn("Can't reach", heal.link()[1])
            self.found = "10.193.4.1"
            self.assertEqual(heal.link()[0], heal.FIXED)
            where.KNOCKED.write_text("127.0.0.1")
            self.assertEqual(heal.link()[0], heal.OK)


if __name__ == "__main__":
    unittest.main()
