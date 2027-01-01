import json, os, threading, time, unittest
from pathlib import Path
from unittest import mock
from athena import call, direct

direct.phone.address = lambda: None  # no test asks a real phone

LIST = """RootTask id=940 bounds=[0,0][1080,2340] displayId=0 userId=0
 configuration={1.0 winConfig={ mBounds=Rect(0, 0 - 1080, 2340)}}
  taskId=940: com.whatsapp/t.A bounds=[0,0][1080,2340] userId=0 visible=true topActivity=ComponentInfo{com.whatsapp/t.A}

RootTask id=50 bounds=[0,0][1080,2340] displayId=0 userId=0
  taskId=51: com.maps/x.A bounds=[0,0][1080,1100] userId=0 visible=true
  taskId=52: com.notes/x.B bounds=[0,1200][1080,2340] userId=0 visible=true

RootTask id=70 bounds=[0,0][1080,2340] displayId=3 userId=0
  taskId=70: com.elsewhere/x.C bounds=[0,0][1080,2340] userId=0 visible=true
"""


class Direct(unittest.TestCase):
    def test_only_the_thrown_app_closes(self):
        """Never one that shares the screen, is on another screen, or Athena itself."""
        did, gone = [], [False]

        def sh(s, c, t=6):
            if "remove" in c:
                did.append(c)
                gone[0] = True
            return LIST.replace("taskId=940", "taskId=1") if gone[0] else LIST

        with (
            mock.patch.object(direct, "sh", sh),
            mock.patch.object(direct, "serial", lambda wake=False: "x"),
        ):
            for app in ("com.maps", "com.elsewhere", "com.gone", direct.APP, "", None, "a; reboot"):
                self.assertFalse(direct.close(app))
            self.assertEqual(did, [])
            self.assertTrue(direct.close("com.whatsapp"))
            self.assertEqual(did, ["am stack remove 940"])
        with mock.patch.object(direct, "serial", lambda wake=False: None):
            self.assertFalse(direct.close("com.whatsapp"))

    def test_pairing(self):
        """Only a phone that read this very picture is let in."""
        name, word, text = direct.code()
        self.assertEqual(text, f"WIFI:T:ADB;S:{name};P:{word};;")
        self.assertNotEqual(direct.code()[1], word)
        with mock.patch.object(direct, "adb", lambda *a, **k: (True, "x")):
            self.assertFalse(direct.finish("10.0.0.7:4001", word))

    def test_pairing_lasts(self):
        """After a restart the app may switch it on again, and a week without the laptop doesn't end
        it."""
        import tempfile

        did = []
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(direct, "KNOWN", Path(d) / "direct"),
            mock.patch.object(direct, "adb", lambda *a, **k: (True, "Successfully paired to x")),
            mock.patch.object(direct, "seen", lambda k: {}),
            mock.patch.object(direct, "here", lambda ip: "s"),
            mock.patch.object(direct, "sh", lambda s, c, **k: did.append(c) or ""),
        ):
            self.assertTrue(direct.finish("10.0.0.7:4001", "word"))
            self.assertTrue(direct.KNOWN.exists())
        self.assertTrue(any("WRITE_SECURE_SETTINGS" in c for c in did))
        self.assertIn("settings put global adb_allowed_connection_time 0", did)

    def test_installed_app_keeps_its_chat(self):
        """Its window says "WhatsApp Web", Chrome calls the page "web.whatsapp.com"."""
        from athena import pick

        tab = {
            "id": 5,
            "active": True,
            "focused": True,
            "alone": True,
            "app": True,
            "url": "https://web.whatsapp.com/",
            "title": "web.whatsapp.com",
            "browser": [7],
            "chat": {"name": "A", "id": "1203630@g.us", "seen": []},
        }

        def thrown(cls, **other):
            with (
                mock.patch.object(pick, "inside", return_value={}),
                mock.patch.object(
                    pick,
                    "from_history",
                    return_value={"url": "https://web.whatsapp.com/", "title": "x", "active": True},
                ),
            ):
                return pick.choices(
                    {
                        "wm_class": cls,
                        "title": "WhatsApp Web",
                        "pid": 7,
                        "fresh": True,
                        "windows": ["WhatsApp Web"],
                    },
                    [{**tab, **other}],
                    [],
                )[0]

        app = "chrome-" + "a" * 32 + "-Default"
        self.assertEqual(thrown(app)["chat"]["id"], "1203630@g.us")
        self.assertNotIn("chat", thrown(app, focused=False))  # another window of Chrome
        self.assertNotIn("chat", thrown(app, app=False))  # an ordinary window
        self.assertNotIn("chat", thrown("google-chrome"))  # its title has to match

    def test_running_call_is_what_goes(self):
        """A chat website that plays and listens is in a call, and then the call goes, not the
        page."""
        from athena import pick, talk

        out, into = (
            [{"index": 4, "source": 9, "properties": {"application.process.id": "71"}}],
            [
                {"index": 5, "sink": 8, "properties": {"application.process.id": "71"}},
                {
                    "index": 6,
                    "sink": 8,
                    "corked": True,
                    "properties": {"application.process.id": "71"},
                },
                {"index": 7, "sink": 8, "properties": {"application.process.id": "99"}},
            ],
        )
        with (
            mock.patch.object(talk, "sound", return_value="4"),
            mock.patch.object(talk, "family", return_value={7, 71}),
            mock.patch.object(
                talk, "told", side_effect=lambda w: into if w == "sink-inputs" else out
            ),
        ):
            self.assertEqual(talk.streams(7), {"sink": {5: 8}, "source": {4: 9}})
            self.assertTrue(talk.running(7))
            out.clear()
            self.assertFalse(talk.running(7))  # a video alone is no call
        tab = {
            "id": 5,
            "active": True,
            "focused": True,
            "url": "https://web.telegram.org/k/#1",
            "title": "Telegram Web",
            "browser": [7],
        }

        def thrown(on):
            with (
                mock.patch.object(pick, "inside", return_value={}),
                mock.patch.object(talk, "running", return_value=on),
                mock.patch.object(talk, "door_for", lambda n: "athena:call/" + n),
            ):
                return pick.choices(
                    {
                        "wm_class": "google-chrome",
                        "title": "Telegram Web - Google Chrome",
                        "pid": 7,
                        "fresh": True,
                        "windows": ["x"],
                    },
                    [tab],
                    [],
                )[0]

        self.assertEqual(
            (thrown(True)["kind"], thrown(True)["value"]), ("call", "athena:call/Telegram")
        )
        self.assertEqual(thrown(False)["kind"], "page")

    def test_call_line(self):
        """Only the phone with this call's key gets in, both hear each other, and a phone that falls
        silent is noticed."""
        import base64, socket, struct
        from athena import carry, talk
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        with mock.patch.object(carry, "my_address", lambda p: "127.0.0.1"):
            url = talk.door_for("Tele gram")
        _, name, ip, port, key = url.split("/")
        key = base64.urlsafe_b64decode(key)
        srv, k = talk.waiting[url]
        self.assertEqual((name, k), ("Tele%20gram", key))
        lines = []
        t = threading.Thread(target=lambda: lines.append(talk.Line(srv, k, 5)))
        t.start()
        a = socket.create_connection((ip, int(port)))
        a.sendall(struct.pack(">I", 40) + b"x" * 40)  # a stranger

        def seal(n, kind, b):
            c = AESGCM(key).encrypt(struct.pack(">IQ", 1, n), bytes([kind]) + b, None)
            return struct.pack(">I", len(c)) + c

        b = socket.create_connection((ip, int(port)))
        b.sendall(seal(0, 0, b'{"t": "ready"}') + seal(1, 3, b"abcd"))
        t.join(5)
        l = lines[0]
        self.assertEqual(l.first, (0, b'{"t": "ready"}'))
        self.assertEqual(l.read(), (3, b"abcd"))
        l.send(3, b"hello")
        (n,) = struct.unpack(">I", b.recv(4))
        self.assertEqual(
            AESGCM(key).decrypt(struct.pack(">IQ", 0, 0), b.recv(n), None), b"\x03hello"
        )
        l.c.settimeout(0.1)
        self.assertRaises(OSError, l.read)
        l.close()
        a.close()
        b.close()
        srv.close()

    def test_call_sound_catches_up(self):
        from athena import talk

        over, slow, got = threading.Event(), threading.Event(), []
        f = talk.Flow(lambda p: (slow.wait(), got.append(p)), over)
        for n in range(200):
            f.put(n)
        self.assertLessEqual(len(f.parts), 20)
        slow.set()
        time.sleep(0.2)
        self.assertEqual(got[-1], 199)
        self.assertLess(len(got), 25)
        over.set()

    def test_user_name_goes_along(self):
        from athena import chat

        w = {
            "app": "com.instagram.android",
            "label": "Instagram",
            "chat": {"name": "Asha", "seen": [], "user": "asha_two"},
        }
        self.assertEqual(chat.of(w)["user"], "asha_two")
        w["chat"]["user"] = "../x"
        self.assertNotIn("user", chat.of(w))

    def test_sound_catches_up(self):
        """After a hiccup the call is soon as fresh as before it."""
        import struct
        from athena import call

        sound = call.Sound.__new__(call.Sound)
        sound.over = threading.Event()
        (r, w), (r2, w2) = os.pipe(), os.pipe()
        out, ages = os.fdopen(r2, "rb", 0), []
        sound._pass(os.fdopen(r, "rb", 0), os.fdopen(w2, "wb", 0))

        def speaker():
            begun = time.time()
            for n in range(250):
                p = b""
                while len(p) < call.PART:
                    q = out.read(call.PART - len(p))
                    if not q:
                        return
                    p += q
                ages.append(time.time() - struct.unpack("<d", p[:8])[0])
                time.sleep(max(0, 0.01 - (time.time() - begun) % 0.01))

        t = threading.Thread(target=speaker, daemon=True)
        t.start()
        begun, held = time.time(), []
        for n in range(250):
            time.sleep(max(0, begun + n * 0.01 - time.time()))
            held.append(struct.pack("<d", time.time()) * (call.PART // 8))
            if not 30 < n < 60:
                [os.write(w, p) for p in held]
                held = []
        os.close(w)
        t.join(2)
        self.assertLess(sorted(ages[-30:])[15], 0.12)

    def test_dead_lines_are_cleared(self):
        """Only those of this phone, and never one that works."""
        did = []

        def adb(*a, **k):
            did.append(a)
            return (
                True,
                "List of devices attached\n10.0.0.7:40001\toffline\n10.0.0.7:40002\tdevice\n10.0.0.70:40003\toffline\n",
            )

        with mock.patch.object(direct, "adb", adb):
            direct.sweep("10.0.0.7")
        self.assertEqual(did[1:], [("disconnect", "10.0.0.7:40001")])

    def test_not_set_up_yet(self):
        """Nothing opens in the middle of a call. One sentence says what to do once, and the call
        stays where it is."""
        from athena import headset

        with (
            mock.patch.object(
                direct,
                "serial",
                lambda wake=False: None if not wake else self.fail("waited for Wireless debugging"),
            ),
            mock.patch.object(headset, "noted", lambda: None),
            mock.patch.object(
                call.subprocess, "Popen", side_effect=AssertionError("something opened")
            ),
        ):
            good, said = call.move({"app": "com.whatsapp"})
            self.assertFalse(good)
            self.assertIn("Calls on the laptop", said)
            self.assertNotIn("code", said)
        with mock.patch.object(headset, "move") as move:
            self.assertFalse(call.move({"app": "dialer", "sim": True})[0])
            move.assert_not_called()


class LeftAlone(unittest.TestCase):
    """Android shows a message each time Wireless debugging is switched on, which can interrupt what
    plays on the phone."""

    def test_nothing_switches_it_on_by_itself(self):
        import inspect
        from athena import ready, heal

        for m in (ready, heal):
            self.assertNotIn("direct.serial", inspect.getsource(m))
            self.assertNotIn('straight"', inspect.getsource(m))

    def test_asked_once_and_no_ports_are_tried(self):
        import tempfile
        from athena import door, redmi

        asked, did = [], []
        with (
            tempfile.NamedTemporaryFile() as f,
            mock.patch.object(direct, "KNOWN", Path(f.name)),
            mock.patch.object(direct.phone, "address", lambda: "10.0.0.7"),
            mock.patch.object(direct, "here", lambda ip: None),
            mock.patch.object(direct, "sweep", lambda ip: None),
            mock.patch.object(direct, "seen", lambda k: {}),
            mock.patch.object(direct, "adb", lambda *a, **k: did.append(a) or (True, "")),
            mock.patch.object(direct.time, "sleep", lambda s: None),
            mock.patch.object(redmi, "open_ports", lambda *a: self.fail("knocked on ports")),
        ):
            with mock.patch.object(
                door, "ask", lambda ip, what, *a: asked.append(what) or {"ok": True}
            ):
                self.assertIsNone(direct.serial(wake=True))
                self.assertEqual(asked, ["straight"])
            with mock.patch.object(door, "ask", lambda ip, what, *a: asked.append(what)):
                self.assertIsNone(direct.serial())
                self.assertEqual(asked, ["straight"])
            with mock.patch.object(door, "ask", side_effect=OSError):
                self.assertIsNone(direct.serial(wake=True))
        self.assertEqual(did, [])


class Notebooks(unittest.TestCase):
    def test_open_notebook_is_thrown_as_one(self):
        """The page that lies open and its cute side go along; the PDF does not."""
        from athena import booklet, pick

        with (
            mock.patch.object(
                booklet,
                "say",
                lambda *a, **k: {
                    "ok": True,
                    "open": True,
                    "folder": "/x/Maths 7% #a",
                    "shown": [0, 3],
                    "kind": "Cute",
                },
            ),
            mock.patch.object(pick, "from_app"),
        ):
            i = pick.choices({"wm_class": "in.grabthrow.Book", "title": "Notes"}, [], [])[0]
        self.assertEqual(
            (i["send"], i["value"]), ("link", "athena:notes/Maths%207%25%20%23a/3/Cute")
        )

    def test_only_new_pages_travel(self):
        """The phone names what it has. A page that was written again comes once more."""
        import cv2, numpy as np, os, tempfile
        from athena import door, shelf

        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(shelf, "HOME", Path(d)),
            mock.patch.object(shelf, "OLD", Path(d) / "none"),
        ):
            for f in ("Maths/01.jpg", "Maths/02.jpg", "Maths/Cute/01.jpg"):
                p = Path(d) / f
                p.parent.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(p), np.full((40, 30, 3), 200, np.uint8))
            got = list(door.notes({"t": "notes"}))
            have = {
                f"{x['book']}/{x['kind']}/{x['page']}": x["mark"]
                for x in got
                if isinstance(x, dict) and x["t"] == "leaf"
            }
            self.assertEqual(sorted(have), ["Maths/Cute/1", "Maths/Photo/1", "Maths/Photo/2"])
            self.assertEqual(got[-1]["t"], "done")
            self.assertEqual(
                [x["t"] for x in door.notes({"t": "notes", "have": have})], ["books", "done"]
            )
            os.utime(Path(d) / "Maths/02.jpg", (5, 5))
            again = [
                x
                for x in door.notes({"t": "notes", "have": have})
                if isinstance(x, dict) and x["t"] == "leaf"
            ]
            self.assertEqual([x["page"] for x in again], [2])
            self.assertEqual(list(door.notes({"t": "cute", "book": "../../etc"}))[0]["ok"], False)


class Chats(unittest.TestCase):
    SAID = {
        "app": "com.whatsapp",
        "label": "WhatsApp",
        "chat": {"name": " Asha ", "seen": ["0123456789abcdef", "not one", 7]},
    }

    def test_what_the_phone_said(self):
        """Only a name and fingerprints are taken, and only from an app that has chats."""
        from athena import chat

        self.assertEqual(
            chat.of(self.SAID),
            {
                "site": "https://web.whatsapp.com/",
                "app": "WhatsApp",
                "name": "Asha",
                "seen": ["0123456789abcdef"],
            },
        )
        for w in (
            {},
            dict(self.SAID, app="some.bank"),
            dict(self.SAID, chat="Asha"),
            dict(self.SAID, chat={"name": " "}),
            dict(self.SAID, chat={"name": "x" * 201}),
        ):
            self.assertIsNone(chat.of(w))

    def test_asks_until_it_is_open(self):
        from athena import chat

        said = iter(["wait", "wait", "open"])
        asked = []
        with mock.patch.object(chat, "step", lambda o: asked.append(o) or next(said)):
            self.assertEqual(chat.follow(chat.of(self.SAID), pause=0), "open")
        self.assertEqual((len(asked), asked[0]["do"], asked[0]["name"]), (3, "chat", "Asha"))
        with mock.patch.object(chat, "step", lambda o: "wait"):
            self.assertEqual(chat.follow(chat.of(self.SAID), most=0.05, pause=0.01), "late")

    def test_open_chat_goes_along(self):
        from athena import pick

        tab = {
            "url": "https://web.whatsapp.com/",
            "title": "WhatsApp",
            "active": True,
            "id": 1,
            "chat": {"name": "Asha", "seen": []},
        }
        self.assertEqual(pick.page(tab)["chat"]["name"], "Asha")
        self.assertNotIn("chat", pick.page(dict(tab, chat=None)))

    def test_websites_may_be_asked(self):
        """Each chat website of the list is one the add-on may look at, unless its address says
        enough, and no other site is."""
        import json
        from athena import pick

        may = json.loads((Path(pick.__file__).parent / "chrome-addon/manifest.json").read_text())[
            "host_permissions"
        ]
        chats = [a for a in pick.PUBLIC if a.get("chat")]
        have = {s for a in chats for s in (a["chat"], *(f"https://{h}/" for h in a["sites"]))}
        for c in (a["chat"] for a in chats if a["name"] not in ("Discord", "Slack", "Messenger")):
            self.assertTrue(any(c.startswith(m[:-1]) for m in may), c)
        self.assertFalse(
            [m for m in may if "//*/" in m], "every page only when somebody switches it on"
        )
        for m in may:
            self.assertTrue(any(c.startswith(m[:-1]) for c in have), m)


class YourChanges(unittest.TestCase):
    """What you do to a notebook, from the phone's side of the door."""

    def setUp(self):
        import cv2, numpy as np, tempfile
        from athena import book, shelf

        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name)
        for p in (
            mock.patch.object(shelf, "HOME", self.home),
            mock.patch.object(shelf, "OLD", self.home / "none"),
            mock.patch.object(book.booklet, "say", lambda *a, **k: None),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.picture = lambda tone: cv2.imencode(".jpg", np.full((40, 30, 3), tone, np.uint8))[
            1
        ].tobytes()
        self.name = "Notes 29 Dec 17.35.25"
        book.begin(self.picture(200), self.name)

    def ask(self, jpeg=None, **w):
        from athena import door

        return door.edit(dict({"t": "edit", "book": self.name}, **w), jpeg)

    def test_drawing(self):
        f = self.home / self.name
        first = (f / "01.jpg").read_bytes()
        a = self.ask(self.picture(90), do="page", page=1, kind="Photo")
        self.assertTrue(a["ok"])
        self.assertEqual((f / "01.jpg").read_bytes(), self.picture(90))
        self.ask(self.picture(50), do="page", page=1, kind="Photo")
        # the page as it was before anything was drawn
        self.assertEqual((f / ".before/Photo-01.jpg").read_bytes(), first)
        self.assertEqual(self.ask(self.picture(90), do="page", page=1, new=True)["page"], 2)
        self.assertTrue((f / (self.name + ".pdf")).exists())

    def test_name(self):
        from athena import shelf

        self.ask(do="rename", name="  Maths \n one ")
        self.assertEqual(shelf.name(self.home / self.name), ("Maths one", "29 Dec, 17:35"))
        self.ask(do="rename", name="")
        self.assertEqual(shelf.name(self.home / self.name)[0], "Notes")

    def test_only_what_is_on_the_shelf(self):
        for name in ("..", "/etc", "", None, "nothing"):
            self.assertFalse(self.ask(self.picture(1), book=name, do="page", page=1)["ok"])
        self.assertFalse(
            self.ask(self.picture(1), book="../x", do="page", page=1, begin=True)["ok"]
        )
        self.assertFalse(self.ask(self.picture(1), do="page", page=1, kind="../..")["ok"])
        self.assertFalse(self.ask(b"no picture", do="page", page=1)["ok"])

    def test_delete_goes_to_the_trash(self):
        import shutil
        from athena import book

        did = []

        def run(a, **k):
            did.append(a)
            shutil.rmtree(a[-1])
            return mock.Mock()

        with mock.patch.object(book.subprocess, "run", run):
            self.assertTrue(self.ask(do="delete")["ok"])
        self.assertEqual(did, [["gio", "trash", str(self.home / self.name)]])
        self.assertTrue(self.ask(do="delete")["ok"])  # said twice

    def test_undo(self):
        from athena import sketch

        s = sketch.Strokes()
        a, b = (
            {"at": [(x, 0.1), (x, 0.9)], "wide": 0.01, "color": "#000000", "marker": False}
            for x in (0.2, 0.6)
        )
        s.add(a)
        s.add(b)
        s.undo()
        self.assertEqual(s.all, [a])
        s.redo()
        self.assertEqual(s.all, [a, b])
        self.assertTrue(s.rub(0.2, 0.5))
        self.assertEqual(s.all, [b])
        s.undo()
        self.assertEqual(s.all, [a, b])
        self.assertFalse(s.rub(0.4, 0.5))
        s.undo()
        s.add(a)
        s.redo()
        self.assertEqual(s.all, [a, a])  # after something new there is nothing to bring back
