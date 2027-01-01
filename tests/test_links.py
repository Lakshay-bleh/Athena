import re, unittest
from unittest import mock
from athena import pick


def there(name, url):
    return next(
        (
            re.sub(p, re.sub(r"\$(\d)", r"\\\1", to), url)
            for a in pick.KNOWN
            if a["name"] == name
            for p, to in a.get("links", ())
            if re.match(p, url)
        ),
        None,
    )


class Links(unittest.TestCase):
    def test_todoist(self):
        """developer.todoist.com/api/v1, "Mobile app URL schemes"."""
        self.assertEqual(
            there("Todoist", "https://app.todoist.com/app/task/6XR4GqQQCW6Gv9h4"),
            "todoist://task?id=6XR4GqQQCW6Gv9h4",
        )
        self.assertEqual(
            there("Todoist", "https://app.todoist.com/app/task/buy-milk-6XR4GqQQCW6Gv9h4?x=1"),
            "todoist://task?id=6XR4GqQQCW6Gv9h4",
        )
        self.assertEqual(
            there("Todoist", "https://app.todoist.com/app/project/home-128501470"),
            "todoist://project?id=128501470",
        )
        self.assertIsNone(
            there("Todoist", "https://app.todoist.com/app/project/home-6XR4GqQQCW6Gv9h4")
        )
        self.assertIsNone(there("Todoist", "https://app.todoist.com/app/today"))

    def test_obsidian(self):
        """help.obsidian.md/uri"""
        o = next(a for a in pick.KNOWN if a["name"] == "Obsidian")
        t = lambda s: pick.in_title(o, s)
        self.assertEqual(
            t("To do & more - My vault - Obsidian v1.8.10"),
            "obsidian://open?vault=My%20vault&file=To%20do%20%26%20more",
        )
        self.assertEqual(
            t("A - B - Work - Obsidian 1.12.4"), "obsidian://open?vault=Work&file=A%20-%20B"
        )
        self.assertIsNone(t("Obsidian"))
        self.assertTrue(there("Obsidian", t("a - b - Obsidian v1.0")))
        got = []
        with mock.patch.object(pick, "inside", return_value={}):
            pick.from_app(
                {"wm_class": "obsidian", "title": "a - b - Obsidian v1.0"},
                [],
                "obsidian",
                "a - b - Obsidian v1.0",
                got.append,
            )
        got = [g for g in got if g]
        self.assertEqual(
            (got[0]["send"], got[0]["value"]), ("link", "obsidian://open?vault=b&file=a")
        )
        self.assertIn("app", [g["send"] for g in got])


if __name__ == "__main__":
    unittest.main()
