import json, os, stat, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from athena import pick, recent

PAGE = {
    "kind": "page",
    "send": "link",
    "value": "https://example.org/a",
    "label": "A pa...",
    "tab": {"title": "(3) A page"},
}


class Recent(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.f = Path(d.name) / "athena/recent.json"
        for p in (mock.patch.object(recent, "FILE", self.f), mock.patch.object(recent, "ON", True)):
            p.start()
            self.addCleanup(p.stop)

    def items(self):
        return json.loads(self.f.read_text())["items"] if self.f.exists() else []

    def test_only_you_can_read_it(self):
        recent.sent(PAGE, {})
        self.assertEqual(stat.S_IMODE(self.f.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.f.parent.stat().st_mode), 0o700)
        (i,) = self.items()
        self.assertEqual(
            (i["way"], i["title"], i["open"]), ("sent", "A page", "https://example.org/a")
        )

    def test_again_is_one_line(self):
        """On the same day. The next day it stands there again."""
        noon = time.mktime((2026, 5, 4, 12, 0, 0, 0, 0, -1))
        for at in (noon, noon + 60, noon + 120, noon + 86400):
            with mock.patch.object(recent.time, "time", lambda at=at: at):
                recent.sent(PAGE, {})
        self.assertEqual(
            [(i["at"], i["n"]) for i in self.items()], [(noon + 86400, 1), (noon + 120, 3)]
        )

    def test_at_most_500(self):
        with recent.kept(True) as d:
            d["items"] = [recent.one("sent", "link", str(n), at=1000 - n) for n in range(500)]
        recent.sent(PAGE, {})
        self.assertEqual(len(self.items()), 500)
        self.assertEqual(self.items()[0]["title"], "A page")

    def test_private_things_are_never_kept(self):
        page = lambda url, title="Hello": {
            "kind": "page",
            "send": "link",
            "value": url,
            "label": title,
            "tab": {"title": title},
        }
        text = lambda t: {"kind": "copied text", "send": "text", "value": t, "label": "x"}
        for item, ctx in (
            (page("https://netbanking.hdfc.bank.in/x"), {}),
            (page("https://www.paypal.com/myaccount"), {}),
            (page("https://vault.bitwarden.com/"), {}),
            (page("https://example.org/reset?token=abc"), {}),
            (page("https://accounts.google.com/v3"), {}),
            (page("https://mail.example.org/1", "482913 is your verification code"), {}),
            (page("https://example.org/", "Sign in - Example"), {}),
            (page("https://example.org/", "Change your password"), {}),
            (text("482913"), {}),
            (text("hunter2!Xq"), {}),
            (text("Your code is 482913"), {}),
            ({"kind": "app", "send": "app", "value": "x", "name": "Bitwarden", "secret": True}, {}),
            ({"kind": "private window", "send": "none", "value": ["private"], "label": ""}, {}),
            (
                {"kind": "screenshot", "send": "files", "value": ["/tmp/a.png"], "label": ""},
                {"wm_class": "org.keepassxc.KeePassXC"},
            ),
            (
                {
                    "kind": "open file",
                    "send": "files",
                    "value": ["/home/x/passwords.txt"],
                    "label": "passwords.txt",
                },
                {},
            ),
        ):
            self.assertEqual(recent.leaving(item, ctx), "no", item)
            recent.sent(item, ctx)
        for w, found in (
            ({"app": "com.phonepe.app", "label": "PhonePe"}, ("app", "x")),
            ({"app": "com.android.chrome", "label": "Chrome", "private": True}, None),
            ({"app": "com.some.bank.app", "label": "My bank"}, None),
            (
                {
                    "app": "com.google.android.gm",
                    "label": "Gmail",
                    "title": "123456 is your login code",
                },
                None,
            ),
        ):
            recent.received(w, found)
        self.assertEqual(self.items(), [])

    def test_ordinary_things_are(self):
        for url, title in (
            ("https://www.youtube.com/watch?v=abc", "How bees see"),
            ("https://en.wikipedia.org/wiki/Session_(jazz)", "Jazz"),
            ("https://github.com/a/b/issues/123456", "Issue 123456"),
            ("https://www.instagram.com/reel/abc/", "A reel"),
            ("https://docs.python.org/3/library/token.html", "token"),
        ):
            self.assertEqual(recent.quiet(url, (title,)), "", url)

    def test_a_chat_is_only_its_app(self):
        chat = {
            "kind": "page",
            "send": "link",
            "value": "https://web.telegram.org/a/#12345",
            "label": "Ann",
            "title": "Ann",
            "tab": {"title": "Ann"},
            "chat": {"name": "Ann", "id": "12345"},
        }
        w = {
            "app": "com.whatsapp",
            "label": "WhatsApp",
            "title": "Ann",
            "chat": {"name": "Ann", "id": "1@s.whatsapp.net"},
        }
        recent.sent(chat, {})
        recent.received(w, ("site", "https://web.whatsapp.com/"))
        recent.sent(
            {"kind": "text", "send": "files", "value": ["/tmp/Ann.txt"], "label": "Ann"},
            {"wm_class": "signal", "app": "Signal"},
        )
        self.assertEqual([i["title"] for i in self.items()], ["Signal", "WhatsApp", "Telegram"])
        self.assertNotIn("Ann", self.f.read_text())
        self.assertNotIn("12345", self.f.read_text())
        recent.change(names=True)
        recent.sent(chat, {})
        self.assertEqual(recent.title(self.items()[0]), "Telegram · Ann")
        self.assertNotIn("12345", self.f.read_text())
        recent.change(names=False)
        self.assertNotIn("Ann", self.f.read_text())

    def test_off_means_off(self):
        recent.change(keep=False)
        recent.sent(PAGE, {})
        self.assertEqual(self.items(), [])
        recent.change(keep=True)
        recent.sent(PAGE, {})
        recent.remove(self.items()[0])
        self.assertEqual(self.items(), [])
        recent.sent(PAGE, {})
        recent.clear()
        self.assertEqual(self.items(), [])

    def test_copied_text_is_not_written_down(self):
        recent.sent(
            {
                "kind": "copied text",
                "send": "text",
                "value": "milk and bread",
                "label": "14 characters",
            },
            {},
        )
        self.assertNotIn("milk", self.f.read_text())
        self.assertEqual(self.items()[0]["title"], "Copied text")

    def test_a_copy_from_the_phone(self):
        recent.received({"copied": "text", "text": "milk and eggs"}, ("copied", None))
        recent.received({"copied": "text", "text": "Xk29-pq7"}, ("copied", None))
        self.assertEqual([i["title"] for i in self.items()], ["Copied text"])
        self.assertNotIn("milk", self.f.read_text())

    def test_a_call_leaves_no_address(self):
        recent.sent(
            {
                "kind": "call",
                "send": "link",
                "value": "athena:call/WhatsApp/10.0.0.2/4000/one-time-key",
                "title": "WhatsApp",
                "label": "WhatsApp call",
            },
            {},
        )
        (i,) = self.items()
        self.assertEqual((i["kind"], i["title"], i["open"]), ("call", "WhatsApp call", ""))
        self.assertNotIn("one-time-key", self.f.read_text())

    def test_a_broken_list_stops_nothing(self):
        self.f.parent.mkdir(parents=True)
        self.f.write_text("{oops")
        recent.sent(PAGE, {})
        self.assertEqual(len(self.items()), 1)
        with mock.patch.object(recent, "FILE", Path("/proc/no/recent.json")):
            recent.sent(PAGE, {})
        self.assertEqual(recent.leaving({}, {}), "no")

    def test_only_what_arrived(self):
        """A throw that came to the laptop is in the list; one that went back is not."""
        from athena import carry
        from tests.test_judge import FakeCard, FakePhone

        for good in (False, True):
            c = carry.Bring(FakePhone(), carry.Judge("phone"), FakeCard())
            c.ready.set()
            c.what, c.found = (
                {"app": "org.example.reader", "label": "Reader", "title": "Bees"},
                ("page", "https://example.org/bees"),
            )
            with (
                mock.patch.object(carry.time, "sleep", lambda s: None),
                mock.patch("athena.bring.show", return_value=(good, False)),
                mock.patch("athena.bring.ask_later"),
                mock.patch.object(carry.Bring, "close_there"),
            ):
                c.land_laptop()
            self.assertEqual(
                [(i["way"], i["title"], i["open"]) for i in self.items()],
                [("received", "Bees", "https://example.org/bees")] if good else [],
            )

    def test_opening_again(self):
        self.assertEqual(
            recent.order({"kind": "link", "open": "https://example.org/a"}),
            ["xdg-open", "https://example.org/a"],
        )
        self.assertIsNone(recent.order({"kind": "file", "open": "/gone.pdf"}))
        self.assertIsNone(recent.order({"kind": "text", "open": ""}))
        self.assertIsNone(recent.order({"kind": "link", "open": "javascript:1"}))
        self.assertEqual(recent.order({"kind": "file", "open": __file__}), ["xdg-open", __file__])

    def test_days(self):
        now = time.mktime((2026, 1, 2, 0, 5, 0, 0, 0, -1))
        self.assertEqual(
            [recent.when(now - s, now) for s in (0, 600, 86400 * 3, 86400 * 30)],
            ["Today", "Yesterday", "Tuesday", "3 December 2025"],
        )


class Players(unittest.TestCase):
    """KDE Connect shows what the phone plays as if it were a player of this laptop. Pausing that
    would stop the video on the phone."""

    NAMES = "(['org.mpris.MediaPlayer2.vlc', 'org.mpris.MediaPlayer2.kdeconnect.mpris_ab12', 'org.freedesktop.DBus'],)"

    def test_the_phone_is_left_alone(self):
        from athena import pick
        from unittest import mock

        asked = []
        with mock.patch.object(
            pick,
            "_bus",
            lambda dest, method, *a: (
                asked.append((dest, method)) or (self.NAMES if method.endswith("ListNames") else "")
            ),
        ):
            pick.pause_music()
            found = pick.players()
        self.assertEqual([p["dest"] for p in found], ["org.mpris.MediaPlayer2.vlc"])
        self.assertEqual(
            [d for d, m in asked if m.endswith("Pause")], ["org.mpris.MediaPlayer2.vlc"]
        )
        self.assertNotIn("kdeconnect", str(asked))

    def test_tests_pause_nothing(self):
        from athena import pick
        from unittest import mock

        with mock.patch.object(pick.subprocess, "run") as run:
            pick._bus("org.mpris.MediaPlayer2.vlc", "org.mpris.MediaPlayer2.Player.Pause")
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
