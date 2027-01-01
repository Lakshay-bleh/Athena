"""How far each known app goes along, without the real apps. Run: .venv/bin/python -m unittest
test_depth"""

import os, re, unittest

os.environ["ATHENA_APPS"] = "/nonexistent"  # your own apps have no part in the tests
from unittest import mock
from athena import bring, check_apps, pick, spot

APPS = {a["name"]: a for a in pick.PUBLIC}


def inside(name, url):
    return next(
        (
            re.sub(p, re.sub(r"\$(\d)", r"\\\1", to), url)
            for p, to in APPS[name].get("links", ())
            if re.match(p, url)
        ),
        None,
    )


def owner(url):
    """The first app in the list for this address, as the phone looks for it."""
    host, path = re.match(r"https://([^/?#]+)([^?#]*)", url).groups()
    for a in pick.PUBLIC:
        for s in a.get("sites", ()):
            h, _, p = s.partition("/")
            if (host == h or host.endswith("." + h)) and (
                not p or path == "/" + p or path.startswith(f"/{p}/")
            ):
                return a["name"]


class ToThePhone(unittest.TestCase):
    def test_every_page_finds_its_app(self):
        for url, name in {
            "https://x.com/someone/status/1": "X",
            "https://www.reddit.com/r/boats/comments/a1/b/": "Reddit",
            "https://www.linkedin.com/posts/a": "LinkedIn",
            "https://www.facebook.com/a/posts/1": "Facebook",
            "https://in.pinterest.com/pin/1/": "Pinterest",
            "https://github.com/example/boats/issues/1": "GitHub",
            "https://hi.wikipedia.org/wiki/A": "Wikipedia",
            "https://www.amazon.in/dp/B0EXAMPLE1": "Amazon",
            "https://www.flipkart.com/a/p/itm1": "Flipkart",
            "https://www.myntra.com/1234567": "Myntra",
            "https://www.meesho.com/a/p/1": "Meesho",
            "https://www.imdb.com/title/tt1/": "IMDb",
            "https://www.netflix.com/watch/1": "Netflix",
            "https://www.primevideo.com/detail/1": "Prime Video",
            "https://www.hotstar.com/in/movies/a/1": "JioHotstar",
            "https://1drv.ms/w/c/a": "Word",
            "https://example.sharepoint.com/:x:/r/a": "Excel",
            "https://example.sharepoint.com/:p:/s/a": "PowerPoint",
            "https://1drv.ms/o/a": "OneNote",
            "https://app.notion.com/p/a-1": "Notion",
            "https://a.notion.site/b": "Notion",
            "https://www.figma.com/design/a/b": "Figma",
            "https://www.canva.com/design/a/edit": "Canva",
            "https://outlook.office365.com/owa/?ItemID=a": "Outlook",
            "https://mail.proton.me/u/0/inbox/a": "Proton Mail",
            "https://mail.zoho.in/zm/": "Zoho Mail",
            "https://m.uber.com/looking?drop[0]=a": "Uber",
            "https://book.olacabs.com/?drop_lat=1": "Ola",
            "https://www.swiggy.com/a": "Swiggy",
            "https://www.zomato.com/a": "Zomato",
            "https://blinkit.com/prn/a/prid/1": "Blinkit",
            "https://www.zepto.com/pn/a": "Zepto",
            "https://www.bigbasket.com/pd/1/a/": "BigBasket",
            "https://us02web.zoom.us/j/1": "Zoom",
            "https://teams.live.com/meet/1": "Teams",
            "https://example.webex.com/meet/a": "Webex",
            "https://meet.google.com/abc-defg-hij": "Google Meet",
            "https://www.makemytrip.com/hotels/a": "MakeMyTrip",
            "https://www.redbus.in/a": "redBus",
            "https://in.bookmyshow.com/movies/a": "BookMyShow",
            "https://www.airbnb.co.in/rooms/1": "Airbnb",
            "https://classroom.google.com/c/a": "Google Classroom",
            "https://www.coursera.org/learn/a": "Coursera",
            "https://www.udemy.com/course/a/": "Udemy",
            "https://www.pw.live/a": "Physics Wallah",
            "https://leetcode.com/problems/two-sum/": "LeetCode",
            "https://www.chess.com/game/1": "Chess.com",
        }.items():
            self.assertEqual(owner(url), name, url)

    def test_a_document_of_the_office(self):
        """The addresses Word, Excel and PowerPoint take on Android: learn.microsoft.com, "Integrate
        with Office from Android applications"."""
        at = "https://example.sharepoint.com/sites/boats/Shared%20Documents/"
        self.assertEqual(
            inside("Word", at + "Plan.docx?web=1"), "ms-word:ofe|u|" + at + "Plan.docx"
        )
        self.assertEqual(inside("Excel", at + "Costs.xlsx"), "ms-excel:ofe|u|" + at + "Costs.xlsx")
        self.assertEqual(
            inside("PowerPoint", at + "Talk.pptx"), "ms-powerpoint:ofe|u|" + at + "Talk.pptx"
        )
        for url in (
            "https://example.sharepoint.com/:w:/r/a",
            at + "Costs.xlsx",
            "https://evil.example/a.docx",
            "https://sharepoint.com.evil.example/a.docx",
        ):
            self.assertIsNone(inside("Word", url), url)

    def test_a_meeting_in_the_browser(self):
        teams = "https://teams.microsoft.com/dl/launcher/launcher.html?url="
        for url, to in (
            (
                "https://app.zoom.us/wc/12345678901/join?from=pwa&pwd=aB.1&uname=Asha",
                "https://zoom.us/j/12345678901?pwd=aB.1",
            ),
            ("https://us02web.zoom.us/wc/join/123456789", "https://us02web.zoom.us/j/123456789"),
            ("https://app.zoom.us/wc/12345678901/start", "https://zoom.us/j/12345678901"),
            (
                teams
                + "%2F_%23%2Fl%2Fmeetup-join%2F19%3Aa%40thread.v2%2F0%3Fcontext%3D%257b%257d&type=meetup-join",
                "https://teams.microsoft.com/l/meetup-join/19:a@thread.v2/0?context=%7b%7d",
            ),
            (teams + "%2F_%23%2Fmeet%2F123%3Fp%3Da", "https://teams.microsoft.com/meet/123?p=a"),
        ):
            self.assertEqual(spot.meeting(url), to)
            self.assertEqual(spot.fresh({"send": "link", "value": url, "tab": {}})[0], to)
        for url in (
            "https://app.zoom.us/wc/home",
            "https://zoom.us/j/123456789?pwd=a",
            "https://zoom.us.evil.example/wc/123456789/join",
            teams + "https%3A%2F%2Fevil.example%2Fmeet%2F1",
            teams + "%2F_%23%2Fcalendar",
            "https://example.com/wc/123456789/join",
        ):
            self.assertEqual(spot.meeting(url), url)

    def test_booking_and_paying_stay(self):
        for url in (
            "https://www.irctc.co.in/nget/booking/psgninput",
            "https://www.irctc.co.in/nget/payment/a",
            "https://www.makemytrip.com/flight/review/?a=1",
            "https://payments.makemytrip.com/a",
            "https://www.airbnb.co.in/book/stays/1",
            "https://secure.booking.com/book.html",
        ):
            self.assertTrue(pick.books(url), url)
        for url in (
            "https://www.airbnb.co.in/rooms/1/reviews",
            "https://www.booking.com/hotel/in/a.html",
            "https://in.bookmyshow.com/movies/the-green-book/1",
            "https://www.makemytrip.com/hotels/",
            "https://example.com/booking/1",
            "https://www.goodreads.com/book/show/1",
            "",
            None,
        ):
            self.assertFalse(pick.books(url), url)

    def test_nor_does_a_picture_of_it(self):
        tab = {
            "id": 4,
            "url": "https://www.airbnb.co.in/book/stays/1",
            "title": "Confirm",
            "active": True,
            "audible": False,
            "focused": True,
            "alone": False,
            "sock": "x",
        }
        ctx = {"wm_class": "google-chrome", "title": "Confirm - Google Chrome", "shot": __file__}
        with mock.patch.object(pick, "inside", return_value={}):
            got = pick.choices(ctx, [tab], [])
        self.assertEqual([(g["kind"], g["send"]) for g in got], [("private window", "none")])
        self.assertIn("booking", got[0]["why"])
        two = [
            {"id": 5, "url": "https://example.com/a"},
            {"id": 6, "url": "https://example.com/b"},
            {"id": 4, "url": tab["url"]},
        ]
        self.assertEqual(
            pick.tabs_item({"id": 5, "picked": two})["value"],
            ["https://example.com/a", "https://example.com/b"],
        )


class ToTheLaptop(unittest.TestCase):
    def setUp(self):
        for name, value in (
            ("laptop_app", lambda *a: None),
            ("ask", mock.Mock(side_effect=OSError)),
        ):
            p = mock.patch.object(bring, name, value)
            p.start()
            self.addCleanup(p.stop)

    def go(self, name, **w):
        return bring.find(dict(w, app=APPS[name]["android"][0], label=name))

    def said(self, name, **w):
        w = dict(w, app=APPS[name]["android"][0], label=name)
        return bring.offer(bring.find(w), w, None)

    def test_the_address_on_the_screen(self):
        """What the phone reads as a number becomes an address there already, see Spot.number."""
        self.assertEqual(
            self.go("GitHub", title="Sails tear", link="https://github.com/example/boats/pull/12"),
            ("page", "https://github.com/example/boats/pull/12"),
        )
        self.assertEqual(
            self.go("Myntra", link="https://www.myntra.com/1234567"),
            ("page", "https://www.myntra.com/1234567"),
        )

    def test_a_mail_by_its_subject(self):
        self.assertEqual(
            self.go("Proton Mail", title="Boats & sails"),
            ("page", "https://mail.proton.me/u/0/all-mail#keyword=Boats%20%26%20sails"),
        )

    def test_a_meeting(self):
        self.assertEqual(
            self.go("Teams", meeting="https://teams.microsoft.com/meet/123?p=a"),
            ("page", "https://teams.microsoft.com/meet/123?p=a"),
        )
        self.assertEqual(
            self.go("Zoom", meeting="https://zoom.us/j/12345678901"),
            ("page", "https://zoom.us/j/12345678901"),
        )

    def test_it_says_when_only_the_app_opened(self):
        self.assertEqual(self.go("Notion", title="Boat plans"), ("site", "https://app.notion.com/"))
        self.assertIn("not at that place", self.said("Notion", title="Boat plans")[0])
        self.assertIsNone(self.said("Notion"))
        for name in ("Outlook", "Figma", "Canva", "Google Classroom", "Uber"):
            self.assertIn("not at that place", self.said(name, title="Something open")[0], name)

    def test_chats_that_hide(self):
        text, acts = self.said("Snapchat", title="Asha")
        self.assertIn("which chat", text)
        self.assertFalse(acts)
        self.assertNotIn("Asha", text)
        with mock.patch.object(bring, "laptop_app", lambda *a: "signal.desktop"):
            self.assertIn("which chat", self.said("Signal")[0])

    def test_a_way_with_an_unsure_start(self):
        w = {"to": "North Gate", "unsure": True}
        self.assertEqual(
            self.go("Google Maps", way=w),
            ("page", "https://www.google.com/maps/dir/?api=1&destination=North%20Gate"),
        )
        self.assertIn("where it starts", self.said("Google Maps", way=w)[0])
        self.assertIsNone(self.said("Google Maps", way={"to": "North Gate"}))

    def test_a_private_step_says_only_the_app(self):
        self.assertNotIn("Goa", str(self.go("MakeMyTrip", private=True, title="Goa")))
        self.assertNotEqual((self.go("MakeMyTrip", private=True) or ("",))[0], "page")


class TheList(unittest.TestCase):
    def test_it_is_well(self):
        self.assertEqual(check_apps.check(pick.PUBLIC), [])

    def app(self, name):
        return next(a for a in pick.PUBLIC if a["name"] == name)

    def test_words_after_a_dash_are_joined_with_dashes(self):
        self.assertEqual(
            bring.fill(self.app("OLX")["find"], "blue shoes"),
            "https://www.olx.in/items/q-blue-shoes",
        )
        self.assertEqual(
            bring.fill("https://shop.example/?q=a-%s", "blue shoes"),
            "https://shop.example/?q=a-blue%20shoes",
        )

    def test_websites_that_moved_are_still_known(self):
        for name, site in (
            ("Threads", "threads.com"),
            ("Zoom", "zoom.com"),
            ("OneNote", "onenote.cloud.microsoft"),
            ("ESPNcricinfo", "cricinfo.com"),
            ("NotebookLM", "notebook.google.com"),
            ("Microsoft Copilot", "copilot.com"),
        ):
            self.assertIn(site, self.app(name)["sites"], name)
        self.assertIn("//www.threads.com/", self.app("Threads")["find"])

    def test_the_newer_package_comes_first(self):
        self.assertEqual(self.app("5paisa")["android"][0], "com.fivepaisa.tradebetter")


if __name__ == "__main__":
    unittest.main()
