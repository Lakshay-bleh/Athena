import json, os, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from athena import carry, later, pick, recent

CTX = {"wm_class": "google-chrome"}


def page(n="a", **more):
    return {
        "kind": "page",
        "send": "link",
        "value": f"https://{n}.example/",
        "label": n,
        "title": n,
        "address": f"https://{n}.example/",
        "tab": {"id": 4, "sock": "/s", "url": f"https://{n}.example/", "title": n},
        **more,
    }


class Line:
    """A phone that does what the test says."""

    def __init__(self, ends, state="ready", early=()):
        self.ends, self.state, self.uploaded, self.said, self.early = (
            ends,
            state,
            1,
            [],
            list(early),
        )

    def start(self):
        pass

    def give(self, item, picture):
        self.item = item

    def say(self, **m):
        self.said.append(m["t"])

    def stop(self, cancel=False):
        self.cancel = cancel

    def event(self):
        if self.early:
            return {"t": self.early.pop(0)}
        return self.ends if "open" in self.said else None


class Later(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = Path(d.name)
        self.said, self.shut, self.kept = [], [], []
        for p in (
            mock.patch.multiple(
                later,
                HOME=self.d,
                FILE=self.d / "waiting.json",
                BOX=self.d / "waiting",
                start=lambda: None,
                tell=self.said.append,
            ),
            mock.patch.object(pick, "RUN", self.d / "run"),
            mock.patch.object(
                pick,
                "chrome_do",
                lambda sock, **m: self.shut.append((m["do"], m["id"], m["url"])) or True,
            ),
            mock.patch.object(recent, "ON", True),
            mock.patch.object(recent, "add", self.kept.append),
        ):
            p.start()
            self.addCleanup(p.stop)

    def first(self):
        with later.list_() as l:
            return l[0]

    def go(self, line):
        with mock.patch.object(later.time, "sleep"):
            later.one(self.first(), line)

    def test_waits_and_lands_once(self):
        self.assertTrue(later.put(page(), CTX))
        w = later.waiting()
        self.assertEqual((w[0]["title"], w[0]["way"], self.kept, self.shut), ("a", "sent", [], []))
        self.assertIn("Waiting", recent.line(w[0]))
        self.assertEqual(later.FILE.stat().st_mode & 0o777, 0o600)
        line = Line({"t": "opened", "how": "itself"})
        self.go(line)
        self.assertEqual(
            (line.said, later.waiting(), self.shut, len(self.kept), self.said),
            (["hold", "open"], [], [("close", 4, "https://a.example/")], 1, []),
        )

    def test_thrown_by_hand_after_all(self):
        later.done(page())
        self.assertFalse((self.d / "waiting.json").exists())
        for n in ("a", "b"):
            later.put(page(n), CTX)
        later.done(page("c"))
        later.done(page("a"))
        self.assertEqual([w["title"] for w in later.waiting()], ["b"])
        later.mark(self.first()["id"], "now")
        later.done(page("b"))
        self.assertEqual(len(later.waiting()), 1)  # it is landing this very moment

    def test_still_away(self):
        later.put(page(), CTX)
        for early in ("locked", "gone", "covered"):
            self.go(Line(None, early=[early]))
            self.assertEqual(len(later.waiting()), 1)
        self.assertEqual((self.shut, self.said), ([], []))
        self.assertTrue(later.drop(later.waiting()[0]["waits"], always=False))

    def test_nobody_knows(self):
        """It may be open there, so it never goes a second time; nothing closes here."""
        for ends in (
            {"t": "gone"},
            {"t": "failed", "why": "no"},
            {"t": "opened", "how": "missing"},
        ):
            later.put(page(), CTX)
            self.go(Line(ends))
            self.assertEqual((later.waiting(), self.shut), ([], []))
        self.assertEqual(len(self.said), 2)

    def test_taken_back(self):
        later.put(page(), CTX)
        i = self.first()
        self.assertTrue(later.drop(i["id"], always=False))
        line = Line({"t": "opened"})
        later.one(i, line)
        self.assertEqual((line.said, self.shut, self.kept), ([], [], []))
        later.put(page(), CTX)
        i = self.first()
        line = Line({"t": "opened"})
        line.give = lambda *a: later.drop(i["id"])
        later.one(i, line)
        self.assertEqual((line.said, self.shut), ([], []))  # taken back on the way
        later.put(page(), CTX)
        later.mark(self.first()["id"], "open")
        self.assertFalse(later.drop(self.first()["id"], always=False))

    def test_a_day(self):
        later.put(page(), CTX)
        later.old(time.time() + 86000)
        self.assertEqual(len(later.waiting()), 1)
        later.old(time.time() + 86500)
        self.assertEqual((later.waiting(), len(self.said)), ([], 1))

    def test_what_cannot_wait(self):
        for i in (
            page(secret=True),
            dict(page(), kind="song"),
            {"kind": "app", "send": "app", "value": "x", "name": "X"},
            {"kind": "copied text", "send": "text", "value": "hunter2", "label": ""},
            dict(page(), value="https://accounts.example.com/login"),
        ):
            self.assertFalse(later.put(i, CTX))
        self.assertEqual(later.waiting(), [])

    def test_files(self):
        (self.d / "run").mkdir()
        shot = self.d / "run/copied.png"
        shot.write_bytes(b"picture")
        mine = self.d / "notes.pdf"
        mine.write_text("pdf")
        later.put(
            {"kind": "copied picture", "send": "files", "value": [str(shot)], "label": "A picture"},
            CTX,
        )
        shot.unlink()
        f = Path(self.first()["item"]["value"][0])
        self.assertEqual(f.read_bytes(), b"picture")
        self.go(Line({"t": "opened", "how": "itself"}))
        self.assertFalse(f.exists())
        with (
            mock.patch.object(pick, "RUN", Path("/nowhere")),
            mock.patch.object(later, "BOX", self.d / "waiting"),
        ):
            real = later.os.path.abspath
            later.put(
                {"kind": "file", "send": "files", "value": ["/usr/bin/env"], "label": "env"}, CTX
            )
            self.assertEqual(self.first()["item"]["value"], ["/usr/bin/env"])
            self.go(Line({"t": "opened", "how": "itself"}))
            self.assertTrue(Path("/usr/bin/env").exists())
        later.put(
            {"kind": "file", "send": "files", "value": ["/usr/bin/not-there"], "label": "x"}, CTX
        )
        self.go(Line({}))
        self.assertEqual(later.waiting(), [])
        self.assertIn("isn't on the laptop", self.said[-1])

    def test_same_thing_twice(self):
        later.put(page(), CTX)
        later.put(page("b"), CTX)
        later.put(page(), CTX)
        self.assertEqual([w["title"] for w in later.waiting()], ["a", "b"])

    def test_when_the_phone_is_away(self):
        for said, away in (
            ({"t": "locked"}, True),
            ({"t": "gone"}, True),
            ({"t": "nocamera"}, False),
        ):
            c = carry.Carry.__new__(carry.Carry)
            c.phone, c.answered, c.back = (
                mock.Mock(event=mock.Mock(side_effect=[said, None])),
                False,
                lambda why=None: why,
            )
            self.assertTrue(c.hand("none", 0, 0.5, 0.5))
            self.assertEqual(c.away, away)


class FromThePhone(unittest.TestCase):
    """The phone kept it, and the laptop is back."""

    def go(self, w, parts=(), awake=True, show=(True, False)):
        from athena import bring, door, parcel

        said, parts = [], list(parts)
        with (
            mock.patch.object(door, "tell", return_value=(None, {"ok": awake})),
            mock.patch.object(bring, "show", return_value=show) as shown,
            mock.patch.object(parcel, "BOX", self.d / "box"),
            mock.patch.object(later, "HOME", self.d),
            mock.patch.object(recent, "received") as kept,
        ):
            later.arrive(w, lambda: parts.pop(0), said.append)
        return said, shown.call_args and shown.call_args[0][0], kept.called

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = Path(d.name)
        p = mock.patch.object(later, "FILE", self.d / "waiting.json")
        p.start()
        self.addCleanup(p.stop)

    def test_page(self):
        w = {"id": "1", "what": {"app": "com.android.chrome", "url": "https://a.example/x"}}
        self.assertEqual(
            self.go(w, awake=False), ([{"t": "begun", "ok": False, "later": True}], None, False)
        )
        said, shown, kept = self.go(w)
        self.assertEqual((said, kept), ([{"t": "begun", "ok": True}], True))
        self.assertIn("https://a.example/x", shown[1])
        # asked twice, opened once
        self.assertEqual(self.go(w), ([{"t": "begun", "ok": True}], None, False))

    def test_file(self):
        what = {"app": "com.pdf", "file": "../a.pdf", "size": 6}
        said, shown, _ = self.go({"id": "2", "what": what}, [b"\2abc", b"\2def", b"\0{}"])
        self.assertEqual([m["t"] for m in said], ["send", "begun"])
        self.assertTrue(said[1]["ok"])
        self.assertEqual(Path(shown[1]).read_bytes(), b"abcdef")
        self.assertEqual(Path(shown[1]).parent, self.d / "box")
        said, shown, _ = self.go({"id": "3", "what": what}, [b"\2abc", b"\0{}"])
        self.assertFalse(said[1]["ok"])
        self.assertIsNone(shown)
        self.assertEqual(len(list((self.d / "box").iterdir())), 1)

    def test_a_call_never_waits(self):
        """Its address holds the key of that one call."""
        self.assertFalse(
            later.put(
                {
                    "kind": "call",
                    "send": "link",
                    "value": "athena:call/WhatsApp/10.0.0.2/4000/key",
                    "label": "WhatsApp call",
                },
                {},
            )
        )
        self.assertFalse(later.FILE.exists())

    def test_all_is_kept(self):
        """A throw to every device is still one after waiting."""
        self.assertIn("all", later.KEEP)

    def test_refused(self):
        for w in (
            {"id": "4"},
            {"what": {}},
            {"id": "5", "what": {"private": True, "url": "https://a.example/"}},
        ):
            self.assertFalse(self.go(w)[0][0]["ok"])


if __name__ == "__main__":
    unittest.main()
