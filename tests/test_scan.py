import hashlib, hmac, json, os, socket, struct, tempfile, threading, unittest
from pathlib import Path
from unittest import mock
import cv2, numpy as np
from athena import asone, box, door, later, parcel, pick, scan


def photo(shade=200):
    im = np.full((400, 300, 3), shade, np.uint8)
    cv2.putText(im, "milk", (60, 200), 0, 2, (0, 0, 0), 4)
    return cv2.imencode(".jpg", im)[1].tobytes()


class Scan(unittest.TestCase):
    WRITER = {"ok": True, "wm_class": "libreoffice-writer", "title": "Letter", "id": 3, "pid": 1}

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.front, self.did, self.shown, self.takes, self.awake = (
            dict(self.WRITER),
            [],
            [],
            True,
            True,
        )
        for o, k, v in (
            (parcel, "BOX", self.dir / "Athena"),
            (later, "HOME", self.dir / "data"),
            (pick, "RUN", self.dir / "run"),
            (door, "tell", self.tell),
            (scan, "show", self.shown.append),
            (scan, "told", lambda *a: None),
            (scan.time, "sleep", lambda s: None),
            (asone, "here", lambda ip: None),
        ):
            p = mock.patch.object(o, k, v)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(scan.paste, "__defaults__", (lambda s: None,))
        p.start()
        self.addCleanup(p.stop)

    def tell(self, sock, wait, **m):
        if m["do"] == "front":
            return mock.Mock(), self.front
        if m["do"] == "awake":
            return mock.Mock(), {"ok": self.awake}
        self.did.append(
            (
                m["do"],
                m.get("id"),
                m.get("type"),
                Path(m["file"]).read_bytes() if "file" in m else None,
            )
        )
        return mock.Mock(), {"ok": self.takes}

    def send(self, *pictures, id="s1", pages=None, typing=None):
        """Over the real encrypted line, the way Door.java does it."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        a, b = socket.socketpair()
        key = b"k" * 32
        self.enterContext(
            mock.patch.object(
                box,
                "asked",
                (lambda *x: typing.pop(0) if len(typing) > 1 else typing[0])
                if typing
                else lambda *x: None,
            )
        )
        t = threading.Thread(target=door.visit, args=(b, key, None))
        t.start()
        said = []
        with a:
            a.settimeout(8)
            theirs, mine = door.exact(a, 16), os.urandom(16)
            c = AESGCM(hmac.new(key, b"athena door" + theirs + mine, hashlib.sha256).digest())
            a.sendall(mine)
            for n, p in enumerate(
                [
                    b"\0"
                    + json.dumps({"t": "scan", "id": id, "pages": pages or len(pictures)}).encode(),
                    *(b"\1" + p for p in pictures),
                ]
            ):
                p = c.encrypt(struct.pack(">IQ", 1, n), p, None)
                a.sendall(struct.pack(">I", len(p)) + p)
            while not said or said[-1]["t"] != "begun":
                (n,) = struct.unpack(">I", door.exact(a, 4))
                said.append(
                    json.loads(
                        c.decrypt(struct.pack(">IQ", 0, len(said)), door.exact(a, n), None)[1:]
                    )
                )
        t.join(5)
        return said

    def files(self):
        return sorted(p.name for p in (self.dir / "Athena").iterdir())

    def test_one_page_into_a_document(self):
        said = self.send(photo())
        self.assertEqual([s["t"] for s in said], ["kept", "begun"])
        self.assertIn("LibreOffice Writer", said[-1]["how"])
        self.assertEqual(
            [(d[0], d[1], d[2]) for d in self.did],
            [("put", 3, "image/png"), ("putback", None, None)],
        )
        self.assertTrue(self.did[0][3].startswith(b"\x89PNG"))
        self.assertEqual(self.shown, [])
        self.assertRegex(self.files()[0], r"^Scan .*\.jpg$")
        self.assertEqual(len(self.files()), 1)
        self.assertEqual(list((self.dir / "run").iterdir()), [])

    def test_several_pages_are_one_pdf(self):
        self.front = {"ok": True, "wm_class": "org.gnome.Calculator", "id": 1}
        self.send(photo(), photo(180), photo(160))
        (f,) = self.files()
        self.assertTrue(f.endswith(".pdf"))
        self.assertIn(b"/Count 3", (self.dir / "Athena" / f).read_bytes())
        self.assertEqual([Path(x).name for x in self.shown], [f])
        self.assertEqual(self.did, [])

    def test_several_pages_go_in_one_by_one(self):
        self.send(photo(), photo(180))
        self.assertEqual([d[0] for d in self.did], ["put", "put", "putback"])
        self.assertTrue(self.files()[0].endswith(".pdf"))

    def test_a_folder_gets_the_file(self):
        self.front = {"ok": True, "wm_class": "org.gnome.Nautilus", "title": "Homework", "id": 9}
        self.send(photo())
        kind, what = self.did[0][2:]
        self.assertEqual(kind, "x-special/gnome-copied-files")
        self.assertEqual(what.decode(), "copy\n" + (self.dir / "Athena" / self.files()[0]).as_uri())
        self.did.clear()
        self.front["title"] = "Athena"
        self.send(photo(90), id="s2")
        self.assertFalse([d for d in self.did if d[0] == "put"])
        self.assertEqual(len(self.shown), 1)  # it is in that folder already

    def test_nothing_is_overwritten(self):
        with mock.patch.object(scan.time, "strftime", lambda f: "Scan 1"):
            self.send(photo(), id="a")
            self.send(photo(120), id="b")
        self.assertEqual(self.files(), ["Scan 1 (2).jpg", "Scan 1.jpg"])

    def test_the_window_went_away(self):
        self.takes = False
        self.assertIn("open", self.send(photo())[-1]["how"])
        self.assertEqual(len(self.shown), 1)
        self.assertEqual(self.did[-1][0], "putback")

    def test_locked_and_twice(self):
        self.awake = False
        self.assertIn("locked", self.send(photo())[-1]["how"])
        self.assertEqual((self.did, self.shown, len(self.files())), ([], [], 1))
        self.assertIn("already", self.send(photo())[-1]["how"])
        self.assertEqual(len(self.files()), 1)  # the Wi-Fi ended before the phone heard the answer

    def test_no_picture_no_file(self):
        for a, n in (((b"MZ" + b"0" * 50,), 1), ((), 999)):
            self.assertFalse(self.send(*a, pages=n)[-1]["ok"])
        self.assertEqual(self.files() if (self.dir / "Athena").exists() else [], [])

    def test_browsers(self):
        self.front = {"ok": True, "wm_class": "google-chrome", "id": 4}
        many = {"many": True, "count": 5}
        self.send(photo(), id="1")
        self.send(photo(), id="2", typing=[{"many": False, "count": 0}])
        self.assertEqual((self.did, len(self.shown)), ([], 2))  # a video, or a search box
        self.send(photo(), id="3", typing=[many])
        self.assertEqual(len(self.shown), 2)
        self.send(photo(), id="4", typing=[{**many, "plain": True}])
        self.assertEqual(len(self.shown), 3)  # only takes text: nothing came in
        self.send(
            photo(),
            id="5",
            typing=[{**many, "plain": True}] * 2 + [{**many, "plain": True, "count": 30}],
        )
        self.assertEqual(len(self.shown), 3)

    def test_which_windows(self):
        none = lambda: None
        for cls, how in (
            ("Gimp-2.10", "pictures"),
            ("org.telegram.desktop", "pictures"),
            ("org.kde.dolphin", "files"),
            ("libreoffice-startcenter", None),
            ("Bitwarden", None),
            ("gnome-terminal-server", None),
            ("", None),
        ):
            self.assertEqual(scan.way({"ok": True, "wm_class": cls}, none), how, cls)
        self.assertIsNone(scan.way({"ok": False, "wm_class": "gimp"}, none))
        self.assertIsNone(scan.way({"ok": True, "wm_class": "nautilus"}, lambda: {"many": False}))


if __name__ == "__main__":
    unittest.main()
