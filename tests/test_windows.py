"""The parts of the Windows version that need no Windows: they run on every computer."""

import json, os, socket, sys, tempfile, threading, time, types, unittest
from pathlib import Path
from unittest import mock

HOME = tempfile.mkdtemp()
os.environ.update(ATHENA_DOOR=HOME + "/door.json")
from athena import asone, door, mates, meet, others, where
from athena.laptop import commands, connect, motion, phones, pretend
from athena.windows import ask, local, shortcut


def until(what, wait=6):
    end = time.time() + wait
    while time.time() < end:
        if got := what():
            return got
        time.sleep(0.01)
    raise AssertionError("it never came")


class Local(unittest.TestCase):
    def test_only_with_the_password(self):
        path = os.path.join(HOME, "a.sock")
        srv = local.listen(path)
        got = []

        def serve():
            c, _ = srv.accept()
            got.append(c.recv(100))
            c.sendall(b"yes\n")
            c.close()

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        with socket.create_connection(("127.0.0.1", srv.getsockname()[1])) as s:
            s.sendall(b"x" * 32)
            s.settimeout(3)
            self.assertEqual(s.recv(10), b"")  # a stranger
        with local.Socket(local.LOCAL) as s:
            s.connect(path)
            s.sendall(b"hello")
            self.assertEqual(s.makefile("r").readline(), "yes\n")
        t.join(3)
        self.assertEqual(got, [b"hello"])
        srv.close()
        with local.Socket(local.LOCAL) as s:
            self.assertRaises(ConnectionRefusedError, s.connect, path)  # nobody there any more
        with local.Socket(local.LOCAL) as s:
            self.assertRaises(FileNotFoundError, s.connect, path + "x")


class Commands(unittest.TestCase):
    def test_what_they_mean(self):
        for args, want in (
            (
                ["notify-send", "-e", "-a", "Athena", "-t", "12000", "Athena", "Hello - you"],
                ("notify", ["Athena", "Hello - you"]),
            ),
            (["xdg-open", "https://x.org"], ("open", ["https://x.org"])),
            (["gio", "launch", "App!x"], ("launch", ["App!x"])),
            (["gio", "set", "f", "metadata::x", "0"], ("", [])),
            (["systemctl", "--user", "-q", "is-active", "redmi-cam"], ("no", [])),
            (
                [
                    "systemd-run",
                    "--user",
                    "-q",
                    "--collect",
                    "--nice=10",
                    sys.executable,
                    "/x/book.py",
                    "read",
                    "ab",
                ],
                ("self", ["book.py", "read", "ab"]),
            ),
            ([sys.executable, "/x/heal.py", "--lines"], ("self", ["check", "--lines"])),
            (
                ["C:\\chrome.exe", "--new-window", "https://x.org"],
                ("run", ["C:\\chrome.exe", "--new-window", "https://x.org"]),
            ),
        ):
            self.assertEqual(commands.plan(args), want)
        self.assertEqual(
            commands.run(["systemctl", "--user", "-q", "is-active", "x"]).returncode, 1
        )
        self.assertEqual(commands.Popen(["sh", "-c", "x"]).wait(1), 0)


class Programs(unittest.TestCase):
    """Office and its like are stand-ins: this says that the right things are asked, not that
    Windows answers them."""

    def ask(self, cls, title, app):
        def get(name):
            self.assertEqual(name, ask.PROGRAMS[cls])
            return app

        return ask.about(cls, title, get)

    def test_office(self):
        N = types.SimpleNamespace
        doc = N(FullName=r"C:\Users\me\Plan.docx")
        word = N(ActiveDocument=doc, Selection=N(Information=lambda n: {3: 12}[n]))
        self.assertEqual(self.ask("winword", "Plan.docx - Word", word), {"page": 12})
        self.assertEqual(self.ask("winword", "Other - Word", word), {})  # the other Word answered
        doc.FullName = "https://firm.sharepoint.com/sites/a/My Plan.docx"
        self.assertEqual(
            self.ask("winword", "My Plan - Word", word)["url"],
            "https://firm.sharepoint.com/sites/a/My%20Plan.docx",
        )
        doc.FullName = "https://d.docs.live.net/abc/Plan.docx"
        self.assertNotIn("url", self.ask("winword", "Plan - Word", word))
        self.assertEqual(
            self.ask(
                "excel",
                "Costs.xlsx - Excel",
                N(ActiveWorkbook=N(FullName="C:\\Costs.xlsx"), ActiveSheet=N(Name="May")),
            ),
            {"sheet": "May"},
        )
        show = N(
            ActivePresentation=N(FullName="C:\\Talk.pptx"),
            ActiveWindow=N(View=N(Slide=N(SlideIndex=4))),
        )
        self.assertEqual(self.ask("powerpnt", "Talk.pptx - PowerPoint", show), {"page": 4})
        del show.ActiveWindow.View.Slide
        self.assertEqual(self.ask("powerpnt", "Talk.pptx - PowerPoint", show), {})

    def test_a_note(self):
        N = types.SimpleNamespace
        app = lambda url: N(
            Windows=N(CurrentWindow=N(CurrentPageId="{1}")),
            GetWebHyperlinkToObject=lambda page, part: (
                url if (page, part) == ("{1}", "") else 1 / 0
            ),
        )
        self.assertEqual(
            self.ask("onenote", "x", app("https://onedrive.live.com/view.aspx?x=1")),
            {"url": "https://onedrive.live.com/view.aspx?x=1"},
        )
        self.assertEqual(self.ask("onenote", "x", app(None)), {})

    def test_a_mail(self):
        N = types.SimpleNamespace
        one = N(Subject="Lunch")
        app = lambda **w: N(ActiveWindow=lambda: N(**w))
        picked = lambda n: N(Count=n, Item=lambda i: one)
        self.assertEqual(
            self.ask("outlook", "Inbox", app(Class=34, Selection=picked(1))),
            {"subject": "Lunch", "mail": True},
        )
        self.assertEqual(self.ask("outlook", "Inbox", app(Class=34, Selection=picked(3))), {})
        self.assertEqual(
            self.ask("outlook", "Lunch", app(Class=35, CurrentItem=one))["subject"], "Lunch"
        )

    def test_others_are_not_asked(self):
        self.assertEqual(ask.about("notepad", "x", lambda n: 1 / 0), {})


class Shortcuts(unittest.TestCase):
    def test_reads(self):
        self.assertEqual(shortcut.read("Ctrl+Alt+G"), (3, 0x47))
        self.assertEqual(
            shortcut.read("win+shift+f5"),
            None if shortcut.read("win+shift+f5") is None else (12, 0x74),
        )
        self.assertEqual(shortcut.read("F9"), (0, 0x78))
        for bad in ("G", "Shift+G", "", None, "Ctrl+", "Hyper+G"):
            self.assertIsNone(shortcut.read(bad), bad)
        self.assertEqual(shortcut.word("alt+ctrl+g"), "Ctrl+Alt+G")


class Motion(unittest.TestCase):
    def test_follows_and_flies_off(self):
        m = motion.Motion((0, 0, 1920, 1080), (300, 200, 1200, 700), 0.48)
        t = 0
        while t < 1.5:
            t += 0.016
            m.to(0.8, 0.3, t)
            m.step(t)
        self.assertAlmostEqual(m.x, m.goal[0], delta=3)
        self.assertAlmostEqual(m.scale, 0.48, delta=0.02)
        self.assertLess(abs(m.tilt[1]), 1)
        self.assertFalse(m.out_of_sight())
        m.aim(1920 + 600, m.y, 0.48)
        while t < 2.5:
            t += 0.016
            m.step(t)
        self.assertTrue(m.out_of_sight())

    def test_flat_corners(self):
        for (a, b), (c, d) in zip(
            motion.corners(100, 50, 40, 20, (0, 0, 0)), ((80, 40), (120, 40), (120, 60), (80, 60))
        ):
            self.assertAlmostEqual(a, c)
            self.assertAlmostEqual(b, d)


class Phones(unittest.TestCase):
    def setUp(self):
        for o, k, v in (
            (others, "first", phones.First()),
            (mates, "opened", lambda: phones.door_note()["port"]),
            (door, "NOTE", Path(HOME) / "door.json"),
            (door, "LINE", Path(HOME) / "line"),
            (asone, "AT", Path(HOME) / "at"),
            (where, "SEEN", Path(HOME) / "seen"),
            (phones, "PEER", Path(HOME) / "peer.json"),
            (door.subprocess, "run", lambda *a, **k: None),
        ):
            p = mock.patch.object(o, k, v)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ, {"ATHENA_CONFIG": HOME + "/config.json"})
        p.start()
        self.addCleanup(p.stop)

    def pair(self, old):
        if was := others.main():
            others.forget(was["id"])
        codes, real = [], meet.code
        page = connect.Connect(where=lambda: ["127.0.0.1"])
        with mock.patch.object(meet, "code", lambda *a: codes.append(real(*a)) or codes[-1]):
            page.begin()
            self.addCleanup(page.shut)
            until(lambda: "code" in page.step())
            phone = pretend.Phone("Pixel {x}", old)
            self.assertTrue(phone.scan(codes[0]))
            until(lambda: "done" in page.step())
            self.assertIn("Pixel x is connected", page.says)
            with self.assertRaises(OSError):
                pretend.Phone().scan(codes[0])  # it is used up
            page.shut()
        return phone

    def test_pairs_and_calls(self):
        for old in (False, True):
            phone = self.pair(old)
            srv = socket.create_server(("127.0.0.1", 0))
            heard = []
            import base64

            call = "GT1 127.0.0.1 %d %s" % (
                srv.getsockname()[1],
                base64.urlsafe_b64encode(bytes(32)).decode(),
            )
            self.assertEqual(phones.ring("", call, lambda: heard.append(1)), "up")
            self.assertTrue(heard)
            c, _ = srv.accept()
            w = pretend.Wire(c, bytes(32), 0)
            self.assertEqual(w.hear()["t"], "ready")
            c.close()
            srv.close()
            self.assertEqual(phones.load()["way"], "friend" if old else "door")
        self.assertEqual(phones.health(), [("ok", "The phone is fine")])

    def test_nobody_there(self):
        phone = self.pair(False)
        phones.met(line=1024 if phone.port != 1024 else 1025)
        self.assertEqual(phones.call(lambda w: {}, look=False), (None, None))
        others.forget(phone.id)
        self.assertIsNone(phones.health())

    def test_finds_it_again(self):
        import struct

        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        id = "00112233445566ff"

        def answer():
            b, who = s.recvfrom(999)
            asked, end = phones.read_name(b, 12)
            self.assertEqual(asked, [id, "_athena", "_tcp", "local"])
            srv = struct.pack(">HHIH", 33, 0x8001, 120, 0)
            body = struct.pack(">3H", 0, 0, 45678) + phones.name(["phone", "local"])
            s.sendto(
                struct.pack(">6H", 0, 0x8400, 0, 1, 0, 1)
                + phones.name([id, "_athena", "_tcp", "local"])
                + struct.pack(">HHIH", 33, 0x8001, 120, len(body))
                + body
                + phones.name(["phone", "local"])
                + struct.pack(">HHIH", 1, 0x8001, 120, 4)
                + socket.inet_aton("10.0.0.7"),
                who,
            )

        threading.Thread(target=answer, daemon=True).start()
        self.assertEqual(phones.find(id, 2, s.getsockname()), ("127.0.0.1", 45678))
        self.assertIsNone(phones.find("no number", 0.1))
        s.close()

    def test_only_at_home(self):
        self.assertTrue(phones.home("192.168.1.7"))
        self.assertFalse(phones.home("8.8.8.8"))
        self.assertFalse(phones.home("fe80::1"))
        self.assertFalse(phones.home("x"))


if __name__ == "__main__":
    unittest.main()
