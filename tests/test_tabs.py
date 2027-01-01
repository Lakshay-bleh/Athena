import json, unittest
from unittest import mock
from athena import bring, carry, pick, recent

T = {
    "id": 2,
    "url": "https://b.example/",
    "title": "B",
    "active": True,
    "focused": True,
    "sock": "/s",
}


def some(*urls):
    return dict(T, picked=[{"id": n, "url": u, "title": f"T{n}"} for n, u in enumerate(urls, 1)])


class Card:
    def __init__(self):
        self.did = []

    def ask(self, **m):
        self.did.append(m)
        return True

    def leave(self):
        pass


class Tabs(unittest.TestCase):
    def test_which(self):
        i = pick.tabs_item(
            some(
                "https://a.example/",
                "https://b.example/",
                "chrome://settings/",
                "file:///home/x.pdf",
            )
        )
        self.assertEqual(
            (i["value"], i["label"], i["front"]),
            (["https://a.example/", "https://b.example/"], "2 tabs", 1),
        )
        for t in (T, some("https://a.example/"), some("https://a.example/", "chrome://newtab/")):
            self.assertIsNone(pick.tabs_item(t))
        with mock.patch.object(pick, "lan", lambda u: None if "localhost" in u else u):
            # that one stays
            self.assertEqual(
                pick.tabs_item(
                    some("https://a.example/", "https://b.example/", "http://localhost:3000/")
                )["label"],
                "2 tabs",
            )

    def test_beats_the_page(self):
        ctx = {"wm_class": "google-chrome", "title": "B - Google Chrome", "pid": 5}
        with mock.patch.object(pick, "inside", return_value={"name": "B - Google Chrome"}):
            self.assertEqual(
                pick.choices(ctx, [some("https://a.example/", "https://b.example/")], [])[0][
                    "kind"
                ],
                "tabs",
            )
        with mock.patch.object(
            pick, "inside", return_value={"name": "B - Google Chrome (Incognito)"}
        ):
            self.assertEqual(
                pick.choices(ctx, [some("https://a.example/", "https://b.example/")], [])[0][
                    "send"
                ],
                "none",
            )

    def test_only_these_close(self):
        c = carry.Carry.__new__(carry.Carry)
        c.item, c.ctx, c.look = (
            pick.tabs_item(some("https://a.example/", "https://b.example/", "chrome://settings/")),
            {},
            "window",
        )
        c.phone, c.card = mock.Mock(tell=None, typed=False), Card()
        shut = []
        with mock.patch.object(
            pick,
            "chrome_do",
            lambda sock, **m: shut.append((sock, m["do"], m["id"], m["url"])) or True,
        ):
            self.assertEqual(c.opened(), "opened")
        self.assertEqual(
            shut,
            [("/s", "close", 1, "https://a.example/"), ("/s", "close", 2, "https://b.example/")],
        )
        self.assertEqual([m["do"] for m in c.card.did], ["close"])
        self.assertFalse(c.card.did[0]["window"])

    def test_the_list(self):
        one = lambda *u: recent.leaving(pick.tabs_item(some(*u)), {"wm_class": "google-chrome"})
        self.assertEqual(one("https://a.example/", "https://b.example/"), "")
        self.assertEqual(one("https://a.example/", "https://web.whatsapp.com/"), "app")
        self.assertEqual(one("https://a.example/", "https://accounts.example.com/login"), "no")
        kept = []
        with mock.patch.object(recent, "ON", True), mock.patch.object(recent, "add", kept.append):
            recent.sent(pick.tabs_item(some("https://a.example/", "https://b.example/")), {})
        self.assertEqual(
            (kept[0]["title"], kept[0]["open"]), ("2 tabs", "https://a.example/ https://b.example/")
        )
        self.assertIsNone(recent.again(kept[0]))
        with mock.patch.object(bring.shutil, "which", return_value="/usr/bin/google-chrome"):
            self.assertEqual(
                recent.order(kept[0])[-3:],
                ["--new-window", "https://a.example/", "https://b.example/"],
            )


if __name__ == "__main__":
    unittest.main()
