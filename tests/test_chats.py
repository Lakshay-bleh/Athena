"""Chats that open by their own number, and the pages of other browsers."""

import json, re, sqlite3, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from athena import chat, pick

HERE = Path(__file__).resolve().parent


def on_phone(name, url):
    """What the phone makes of an address, in the order it tries."""
    app = next(a for a in pick.PUBLIC if a["name"] == name)
    return [
        re.sub(p, re.sub(r"\$(\d)", r"\\\1", to), url)
        for p, to in app.get("links", ())
        if re.fullmatch(p, url)
    ]


class Addresses(unittest.TestCase):
    def test_discord(self):
        for url, to in (
            ("https://discord.com/channels/111/222", "111/222"),
            ("https://discord.com/channels/@me/333", "@me/333"),
            ("https://canary.discord.com/channels/111/222/999", "111/222"),
        ):
            self.assertEqual(on_phone("Discord", url)[0], "https://discord.com/channels/" + to)
        self.assertEqual(
            on_phone("Discord", "https://discord.com/channels/111/222/threads/444")[0],
            "https://discord.com/channels/111/444",
        )
        for url in (
            "https://discord.com/channels/@me",
            "https://discord.com/blog/222",
            "https://discord.com.example.org/channels/1/2",
        ):
            self.assertEqual(on_phone("Discord", url), [])

    def test_slack(self):
        for id in ("C0DEF", "D0DEF", "G0DEF"):
            self.assertEqual(
                on_phone("Slack", "https://app.slack.com/client/T0ABC/" + id),
                ["slack://channel?team=T0ABC&id=" + id],
            )
        self.assertEqual(on_phone("Slack", "https://app.slack.com/client/T0ABC/later"), [])

    def test_messenger(self):
        """The website is part of Facebook since April 2026. Its other pages are not chats."""
        for site in ("www.facebook.com/messages", "www.messenger.com"):
            self.assertEqual(
                on_phone("Messenger", f"https://{site}/t/100001/"),
                ["https://www.messenger.com/t/100001", "https://m.me/100001"],
            )
            # a locked chat's number is not the person's
            self.assertEqual(
                on_phone("Messenger", f"https://{site}/e2ee/t/7000"),
                ["https://www.messenger.com/e2ee/t/7000"],
            )
        for url in (
            "https://www.facebook.com/messages/",
            "https://www.facebook.com/asha/t/1",
            "https://www.facebook.com/messages/t/",
        ):
            self.assertEqual(on_phone("Messenger", url), [])


class FromThePhone(unittest.TestCase):
    def said(self, app, **c):
        return chat.of(
            {
                "app": app,
                "label": "The app",
                "chat": {"name": "Asha", "seen": ["0123456789abcdef"], **c},
            }
        )

    def test_a_name_is_not_enough(self):
        """Nobody goes looking for it: the app opens and one sentence says why."""
        for app in (
            "com.discord",
            "com.Slack",
            "com.microsoft.teams",
            "com.facebook.orca",
            "com.google.android.apps.messaging",
        ):
            with mock.patch.object(chat, "step", side_effect=AssertionError("asked")):
                self.assertEqual(chat.follow(self.said(app)), "unsaid", app)
        self.assertIn("unsaid", chat.WHY)
        self.assertNotIn("unsaid", self.said("com.whatsapp"))
        # only Google Messages goes by a number
        self.assertTrue(self.said("com.discord", id="+15550100").get("unsaid"))

    def test_a_number_is(self):
        c = self.said("com.google.android.apps.messaging", id="+15550100")
        asked = []
        with mock.patch.object(chat, "step", lambda o: asked.append(o) or "open"):
            self.assertEqual(chat.follow(c), "open")
        self.assertEqual(asked[0]["id"], "+15550100")
        for bad in ("Asha", "12", "1;2", "+1555 0100", None):
            self.assertTrue(
                self.said("com.google.android.apps.messaging", id=bad).get("unsaid"), bad
            )


class FromTheLaptop(unittest.TestCase):
    TAB = {
        "id": 4,
        "url": "https://teams.microsoft.com/v2/",
        "title": "Chat",
        "active": True,
        "focused": True,
    }

    def test_a_chat_without_a_name_goes_too(self):
        self.assertEqual(
            pick.page(dict(self.TAB, chat={"id": "19:a@thread.v2", "seen": []}))["chat"]["id"],
            "19:a@thread.v2",
        )
        self.assertNotIn("chat", pick.page(dict(self.TAB, chat={"seen": []})))

    def test_calls_there_stay_what_they_were(self):
        from athena import talk

        with (
            mock.patch.object(talk, "running", lambda pid: True),
            mock.patch.object(talk, "door_for", lambda n: "athena:call/x"),
        ):
            app = lambda n: next(a for a in pick.PUBLIC if a["name"] == n)
            self.assertIsNone(pick.call_in({"pid": 5}, app("Discord")))
            self.assertEqual(pick.call_in({"pid": 5}, app("WhatsApp"))["kind"], "call")


class Browsers(unittest.TestCase):
    def first(self, cls, title, tabs, said={}):
        with (
            mock.patch.object(pick, "inside", lambda *_: dict(said)),
            mock.patch.object(pick, "from_history", lambda *_, **k: None),
        ):
            return (
                pick.choices(
                    {"wm_class": cls, "title": title, "pid": 9, "fresh": True, "windows": [title]},
                    tabs,
                    [],
                )
                or [None]
            )[0]

    def test_firefox_with_the_add_on(self):
        tab = {
            "id": 4,
            "url": "https://example.com/a?b=1#c",
            "title": "News",
            "active": True,
            "focused": True,
            "browser": [5],
            "fox": True,
        }
        i = self.first("firefox_firefox", "News \u2014 Mozilla Firefox", [tab])
        self.assertEqual((i["value"], i["tab"]["id"]), (tab["url"], 4))
        self.assertIsNone(self.first("firefox_firefox", "Newsletter \u2014 Mozilla Firefox", [tab]))
        # another page, another browser
        self.assertIsNone(self.first("google-chrome", "News - Google Chrome", [tab]))
        self.assertEqual(
            self.first("firefox_firefox", "News \u2014 Mozilla Firefox Private Browsing", [tab])[
                "send"
            ],
            "none",
        )
        # the window itself says it
        self.assertEqual(
            self.first(
                "firefox_firefox",
                "Other \u2014 Mozilla Firefox",
                [tab],
                {"url": "https://example.com/other"},
            )["value"],
            "https://example.com/other",
        )

    def test_edge_and_brave_with_the_add_on(self):
        for cls, name in (
            ("microsoft-edge", "Personal - Microsoft\u200b Edge"),
            ("brave-browser", "Brave"),
        ):
            self.assertEqual(
                self.first(
                    cls,
                    "News - " + name,
                    [
                        {
                            "id": 4,
                            "url": "https://example.com/a",
                            "title": "News",
                            "active": True,
                            "focused": True,
                            "browser": [9],
                        }
                    ],
                )["tab"]["id"],
                4,
            )

    def test_edge_puts_more_into_its_title(self):
        """Only the name of a profile it really has is taken off, else "Report - Example" could
        become the page "Report"."""
        with tempfile.TemporaryDirectory() as d:
            box = Path(d) / ".config/microsoft-edge"
            (box / "Default").mkdir(parents=True)
            (box / "Local State").write_text(
                json.dumps({"profile": {"info_cache": {"Default": {"name": "Personal"}}}})
            )
            db = sqlite3.connect(box / "Default/History")
            db.execute("create table urls (url, title, last_visit_time)")
            db.executemany(
                "insert into urls values (?, ?, ?)",
                [
                    ("https://example.com/report", "Report", 13_400_000_000_000_000),
                    ("https://example.com/news", "News - A", 13_400_000_000_000_000),
                ],
            )
            db.commit()
            db.close()
            look = lambda t: (pick.from_history(t, Path(d), "microsoft-edge") or {}).get("url")
            self.assertEqual(
                look("Report and 2 more pages - Personal - Microsoft\u200b Edge"),
                "https://example.com/report",
            )
            self.assertEqual(
                look("News - A - Personal - Microsoft Edge"), "https://example.com/news"
            )
            self.assertIsNone(look("Report - Example - Microsoft Edge"))


class AddOn(unittest.TestCase):
    MANIFEST = json.loads((HERE / "chrome-addon/manifest.json").read_text())

    def test_firefox_loads_the_same_files(self):
        """Firefox reads the list in the manifest, the others the line at the top of worker.js."""
        line = re.search(r"importScripts\((.+?)\)", (HERE / "chrome-addon/worker.js").read_text())[
            1
        ]
        both = self.MANIFEST["background"]
        self.assertEqual(
            both["scripts"], re.findall(r'"([\w.]+)"', line) + [both["service_worker"]]
        )
        self.assertTrue(all((HERE / "chrome-addon" / f).exists() for f in both["scripts"]))
        self.assertIn(
            self.MANIFEST["browser_specific_settings"]["gecko"]["id"],
            (HERE / "install.sh").read_text(),
        )

    def test_host_says_which_browser(self):
        for args, end in (
            (["/x/in.grabthrow.host.json", "grab-throw@athena"], "-fox"),
            (["chrome-extension://abc/"], ""),
        ):
            with tempfile.TemporaryDirectory() as d:
                p = subprocess.Popen(
                    [sys.executable, str(HERE / "host.py"), *args],
                    env={"XDG_RUNTIME_DIR": d},
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                )
                want = Path(d) / f"grab-throw/chrome-{p.pid}{end}.sock"
                until = time.time() + 5
                while not want.exists() and time.time() < until:
                    time.sleep(0.02)
                self.assertTrue(want.exists())
                p.stdin.close()
                p.wait(5)
                p.stdout.close()
                self.assertFalse(want.exists())


if __name__ == "__main__":
    unittest.main()
