"""Run: .venv/bin/python -m unittest test_spot"""

import json, os, unittest

os.environ["ATHENA_APPS"] = "/nonexistent"  # your own apps have no part in the tests
from unittest import mock
from athena import bring, carry, chat, parcel, pick, recent, spot

TAB = {
    "id": 4,
    "url": "https://example.com/a",
    "title": "A page",
    "active": True,
    "audible": False,
    "focused": True,
    "alone": False,
    "sock": "x",
}


def item(url, **tab):
    t = dict(TAB, url=url, **tab)
    return dict(pick.link(url, t["title"], tab=t), address=url)


class Places(unittest.TestCase):
    def test_a_second_in_the_address(self):
        for url, to in (
            ("https://www.youtube.com/watch?v=abc", "https://www.youtube.com/watch?v=abc&t=75s"),
            (
                "https://www.youtube.com/watch?t=3s&v=abc#x",
                "https://www.youtube.com/watch?v=abc&t=75s",
            ),
            ("https://youtu.be/abc", "https://youtu.be/abc?t=75s"),
            ("https://open.spotify.com/episode/a1", "https://open.spotify.com/episode/a1?t=75"),
            ("https://vimeo.com/123", "https://vimeo.com/123#t=75s"),
            ("https://soundcloud.com/a/b", "https://soundcloud.com/a/b#t=1:15"),
            ("https://example.com/film.mp4", "https://example.com/film.mp4#t=75"),
            ("https://www.twitch.tv/videos/12", "https://www.twitch.tv/videos/12?t=75s"),
        ):
            self.assertEqual(spot.timed(url, 75.4), to)
            self.assertEqual(spot.timed(url, 2), url)
        for url in (
            "https://open.spotify.com/track/a1",
            "https://music.youtube.com/watch?v=abc",
            "https://www.jiosaavn.com/song/a/b",
            "https://www.youtube.com/",
            "https://example.com/a",
            "https://soundcloud.com/a/sets/b",
        ):
            self.assertEqual(spot.timed(url, 75), url)  # nothing is made up

    def test_one_song(self):
        self.assertTrue(spot.same("Long Way (Live)", "long way live"))
        self.assertTrue(spot.same("Long Way", "Long Way - The Band", 200, 201))
        for a in (
            ("Long Way", "Long Way - The Band"),
            ("Long Way", "Long Way", 200, 260),
            ("", ""),
            ("One", "One More", 200, 200),
            ("Long Way", "Other"),
        ):
            self.assertFalse(spot.same(*a), a)

    def test_words_on_a_page(self):
        w = spot.words("https://example.com/a", "One-two, three & four five")
        self.assertEqual(
            w, "https://example.com/a#:~:text=One%2Dtwo%2C%20three%20%26%20four%20five"
        )
        self.assertEqual(
            spot.words("https://example.com/a#part", "one two three four"),
            "https://example.com/a#part:~:text=one%20two%20three%20four",
        )
        for url, text in (
            ("https://example.com/#/a", "one two three four"),
            ("https://example.com/#a=1&b", "one two three four"),
            ("https://example.com/", "one two"),
            ("https://example.com/", None),
        ):
            self.assertEqual(spot.words(url, text), url)

    def test_a_way(self):
        g = "https://www.google.com/maps/dir/"
        self.assertEqual(
            spot.way(
                g + "Old+Harbour,+Exampleton/North+Gate/@1.2,3.4,12z/data=!3m1!4b1!4m2!4m1!3e2"
            ),
            g
            + "?api=1&origin=Old%20Harbour%2C%20Exampleton&destination=North%20Gate&travelmode=walking",
        )
        self.assertEqual(
            spot.way(g + "A+Street/B+Street/C+Street/@1,2,3z/data=!3e0"),
            g
            + "?api=1&origin=A%20Street&destination=C%20Street&waypoints=B%20Street&travelmode=driving",
        )
        # from where you are
        self.assertEqual(spot.way(g + "/North+Gate/@1,2,3z"), g + "?api=1&destination=North%20Gate")
        for url in (
            g + "A//@1,2,3z",
            g,
            "https://www.google.com/maps/place/A/@1,2,3z",
            "https://example.com/maps/dir/A/B",
            "https://google.evil.example/maps/dir/A/B",
            g + "?api=1&destination=A",
        ):
            self.assertEqual(spot.way(url), url)

    def test_a_product(self):
        self.assertEqual(
            spot.product(
                "https://www.amazon.in/Blue-Shoes/dp/B0EXAMPLE1/ref=sr_1_3?keywords=shoes&th=1"
            ),
            "https://www.amazon.in/dp/B0EXAMPLE1?th=1&psc=1",
        )
        # another size was chosen since
        self.assertEqual(
            spot.product("https://www.amazon.in/gp/product/B0EXAMPLE1", "B0EXAMPLE2"),
            "https://www.amazon.in/dp/B0EXAMPLE2?th=1&psc=1",
        )
        self.assertEqual(
            spot.product("https://www.flipkart.com/blue-shoes/p/itm12ab?pid=SHOE9&lid=x&q=shoes"),
            "https://www.flipkart.com/blue-shoes/p/itm12ab?pid=SHOE9",
        )
        self.assertEqual(
            spot.product("https://www.myntra.com/shoes/maker/blue-shoes/1234567/buy?src=x"),
            "https://www.myntra.com/shoes/maker/blue-shoes/1234567/buy",
        )
        for url in (
            "https://www.amazon.in/s?k=shoes",
            "https://www.flipkart.com/search?q=shoes",
            "https://www.myntra.com/shoes",
            "https://amazon.evil.example/dp/B0EXAMPLE1",
        ):
            self.assertEqual(spot.product(url), url)

    def test_a_draft(self):
        self.assertEqual(
            spot.mail(
                {
                    "to": ["asha@example.com", "Asha", 5],
                    "cc": [],
                    "subject": " ",
                    "text": "Hello\nthere",
                }
            ),
            {"to": ["asha@example.com"], "text": "Hello\nthere"},
        )
        for d in (None, {}, {"to": [], "subject": "", "text": "  "}, "x"):
            self.assertIsNone(spot.mail(d))


class Leaving(unittest.TestCase):
    """From the laptop. seen: what the page says at the grab."""

    def go(self, i, seen, players=()):
        with (
            mock.patch.object(pick, "chrome_ask", return_value={"ok": True, "spot": seen}) as ask,
            mock.patch.object(pick, "players", return_value=list(players)),
        ):
            r = spot.fresh(i)
        self.asked = ask
        return r

    def test_a_film_in_a_page(self):
        url, more = self.go(
            item("https://www.youtube.com/watch?v=abc&t=9s"),
            {"at": 100.7, "long": 300, "runs": True, "song": "A Film"},
        )
        self.assertEqual(
            (url, more),
            (
                "https://www.youtube.com/watch?v=abc&t=100s",
                {"at": 100, "long": 300, "runs": True, "song": "A Film"},
            ),
        )

    def test_a_song_in_a_list(self):
        url, more = self.go(
            item("https://open.spotify.com/playlist/p1"),
            {"song": "Long Way", "link": "https://open.spotify.com/track/t1"},
            [
                {
                    "dest": "c",
                    "name": "chromium",
                    "title": "Long Way",
                    "at": 42.5,
                    "long": 200,
                    "playing": True,
                }
            ],
        )
        self.assertEqual(
            (url, more["at"], more["song"]), ("https://open.spotify.com/track/t1", 42, "Long Way")
        )
        self.assertEqual(
            self.go(
                item("https://open.spotify.com/playlist/p1"),
                {"song": "x", "link": "https://evil.example/track/t1"},
            )[0],
            "https://open.spotify.com/playlist/p1",
        )

    def test_a_player_of_its_own(self):
        i = dict(
            pick.link("https://open.spotify.com/track/t1", "Long Way", "song"),
            player="org.mpris.MediaPlayer2.spotify",
        )
        self.assertEqual(
            self.go(
                i,
                {},
                [
                    {
                        "dest": i["player"],
                        "name": "spotify",
                        "title": "Long Way",
                        "at": 61,
                        "long": 200,
                        "playing": True,
                    }
                ],
            )[1],
            {"at": 61, "long": 200, "runs": True, "song": "Long Way"},
        )
        self.asked.assert_not_called()

    def test_an_ordinary_page(self):
        self.assertEqual(
            self.go(item("https://example.com/a"), {"words": "one two three four"}),
            ("https://example.com/a", {"words": "one two three four"}),
        )
        self.assertEqual(self.go(item("https://example.com/a"), {}), ("https://example.com/a", {}))

    def test_a_copied_link_is_left_alone(self):
        self.assertEqual(
            self.go(dict(pick.link("https://example.com/a", ""), kind="copied link"), {"at": 9})[1],
            {},
        )
        self.asked.assert_not_called()

    def test_half_written(self):
        """It goes only over the line to the phone. The list of throws, the diary and the address
        know nothing of it, and it stays open here."""
        said = {"mail": {"to": ["asha@example.com"], "subject": "Boats", "text": "a secret line"}}
        i = item("https://mail.google.com/mail/u/0/#inbox?compose=new")
        url, more = self.go(i, said)
        self.assertEqual(more["mail"]["text"], "a secret line")
        self.assertNotIn("secret", url + json.dumps(i) + recent.leaving(i, {}))
        # only in a chat
        self.assertNotIn(
            "typed", self.go(item("https://example.com/"), {"typed": "a secret line"})[1]
        )
        self.assertEqual(
            self.go(
                dict(item("https://web.whatsapp.com/"), chat={"name": "Asha"}),
                {"typed": "see you at"},
            )[1],
            {"typed": "see you at"},
        )

        class P:
            typed = True
            stop = lambda s: None

        c = carry.Carry.__new__(carry.Carry)
        c.phone, c.item, c.ctx, c.look, c.card = P(), i, {}, "window", mock.Mock()
        with mock.patch.object(carry.time, "sleep"), mock.patch.object(pick, "close_tab") as close:
            c.opened()
            close.assert_not_called()
        c.card.ask.assert_called_with(do="back")

    def test_no_answer_is_no_harm(self):
        class P(carry.Phone):
            __init__ = lambda s: None

        with (
            mock.patch.object(spot, "fresh", side_effect=ValueError("a secret line")),
            mock.patch("builtins.print") as out,
        ):
            self.assertEqual(
                P()._fresh(item("https://example.com/a")), ("https://example.com/a", {})
            )
        self.assertNotIn("secret", str(out.call_args))


class Coming(unittest.TestCase):
    """From the phone."""

    def setUp(self):
        for name, value in (
            ("laptop_app", lambda *a: None),
            ("ask", mock.Mock(side_effect=OSError)),
        ):
            p = mock.patch.object(bring, name, value)
            p.start()
            self.addCleanup(p.stop)

    def go(self, app, **w):
        return bring.find(dict(w, app=app, label="x"))

    def test_songs(self):
        m = {
            "app": "com.spotify.music",
            "title": "Long Way",
            "artist": "The Band",
            "id": "spotify:track:t1",
            "at": 61000,
            "long": 200000,
            "runs": True,
        }
        w = {"app": m["app"], "label": "x", "media": m}
        found = bring.find(w)
        self.assertEqual(found, ("page", "https://open.spotify.com/track/t1"))
        self.assertEqual(spot.after(w, found), {"song": "Long Way", "long": 200, "at": 61})
        with mock.patch.object(bring, "laptop_app", lambda *a: "spotify.desktop"):
            found = bring.find(w)
            self.assertEqual(found, ("address", "spotify:track:t1"))
            self.assertEqual(spot.after(w, found)["open"], "spotify:track:t1")
            self.assertEqual(bring.find(dict(w, media=dict(m, id="")))[0], "app")
        self.assertEqual(
            self.go(m["app"], media=dict(m, id="spotify:episode:e1"))[1],
            "https://open.spotify.com/episode/e1?t=61",
        )
        self.assertEqual(
            self.go(m["app"], media=dict(m, id="")), ("front", "https://open.spotify.com/")
        )
        for bad in (None, ("front", "https://x.example/")):
            self.assertIsNone(spot.after(w, bad))
        self.assertIsNone(spot.after(dict(w, private=True), found))
        self.assertIsNone(spot.after(dict(w, app="com.other"), found))
        self.assertIsNone(spot.after(w, ("page", "https://www.youtube.com/watch?v=a&t=61s")))

    def test_the_very_song_on_jiosaavn(self):
        row = lambda title, who, long, url="https://www.jiosaavn.com/song/x/1": {
            "title": title,
            "perma_url": url,
            "more_info": {"duration": str(long), "artistMap": {"artists": [{"name": who}]}},
        }
        go = lambda *rows, **m: (
            lambda: bring.find(
                {
                    "app": "com.jio.media.jiobeats",
                    "label": "x",
                    "media": {
                        "app": "com.jio.media.jiobeats",
                        "title": "Long Way & Back",
                        "artist": "The Band, Asha Example",
                        "at": 30000,
                        "long": 200000,
                        **m,
                    },
                }
            )
        )

        def ask(rows, **m):
            with mock.patch.object(bring, "ask", return_value=json.dumps({"results": rows})):
                return go(**m)()

        good = row(
            "Long Way &amp; Back", "The Band", 201, "https://www.jiosaavn.com/song/long-way/2"
        )
        self.assertEqual(
            ask(
                [
                    row("Long Way", "The Band", 200),
                    row("Long Way &amp; Back", "Copiers", 200),
                    row("Long Way &amp; Back", "The Band", 260),
                    {},
                    good,
                ]
            ),
            ("page", "https://www.jiosaavn.com/song/long-way/2"),
        )
        for rows, m in (
            ([row("Long Way &amp; Back", "Copiers", 200)], {}),
            ([good], {"long": 0}),
            ([dict(good, perma_url="https://evil.example/a")], {}),
            ("x", {}),
        ):
            self.assertEqual(ask(rows, **m)[0], "front")

    def test_pages(self):
        chrome = {"app": "com.android.chrome", "label": "Chrome"}
        film = {"app": "com.android.chrome", "title": "A Film", "at": 61000}
        self.assertEqual(
            bring.find(dict(chrome, url="example.com/a", words="one two three four"))[1],
            "https://example.com/a#:~:text=one%20two%20three%20four",
        )
        self.assertEqual(
            bring.find(
                dict(chrome, url="m.youtube.com/watch?v=a", title="A Film - YouTube", media=film)
            )[1],
            "https://m.youtube.com/watch?v=a&t=61s",
        )
        # that plays in another tab
        self.assertNotIn(
            "t=",
            bring.find(dict(chrome, url="m.youtube.com/watch?v=a", title="Another", media=film))[1],
        )
        self.assertEqual(
            bring.find(
                {
                    "app": "in.amazon.mShop.android.shopping",
                    "label": "x",
                    "link": "https://www.amazon.in/dp/B0EXAMPLE1/ref=x",
                }
            )[1],
            "https://www.amazon.in/dp/B0EXAMPLE1?th=1&psc=1",
        )

    def test_a_way(self):
        self.assertEqual(
            self.go(
                "com.google.android.apps.maps",
                title="North Gate",
                way={"to": "North Gate", "from": "Old Harbour", "mode": "transit"},
            )[1],
            "https://www.google.com/maps/dir/?api=1&origin=Old%20Harbour&destination=North%20Gate&travelmode=transit",
        )

    def test_a_mail_being_written(self):
        w = {
            "app": "com.google.android.gm",
            "label": "Gmail",
            "subject": "Boats",
            "mail": {"to": ["asha@example.com"], "subject": "Boats", "text": "a secret line"},
        }
        found = bring.find(w)
        self.assertEqual(found, ("page", chat.COMPOSE))
        self.assertEqual(chat.letter(w), {"mail": w["mail"]})
        self.assertIsNone(chat.letter(dict(w, private=True)))
        self.assertIsNone(chat.letter(dict(w, app="x")))
        self.assertEqual(
            chat.of({"app": "com.whatsapp", "chat": {"name": "Asha"}, "typed": "see you at"})[
                "text"
            ],
            "see you at",
        )
        self.assertNotIn(
            "text", chat.of({"app": "com.whatsapp", "chat": {"name": "Asha"}, "typed": "  "})
        )
        with mock.patch.object(chat.subprocess, "Popen") as run:
            chat.begin({"mail": w["mail"]})
            self.assertNotIn("secret", str(run.call_args))
            # not on a command line, which others can read
            self.assertIn("secret", str(run.return_value.stdin.write.call_args))

    def test_follow(self):
        """Only this song is led to the second, and only once it plays."""
        now = [
            {
                "dest": "a",
                "name": "vlc",
                "title": "Other",
                "at": 1,
                "long": 9,
                "playing": True,
                "url": "",
            },
            {
                "dest": "b",
                "name": "chromium",
                "title": "Long Way",
                "at": 1,
                "long": 200,
                "playing": False,
                "url": "",
            },
        ]
        want = {"song": "Long Way", "long": 200, "at": 61}
        with (
            mock.patch.object(pick, "players", return_value=now),
            mock.patch.object(pick, "_bus") as bus,
        ):
            self.assertFalse(spot.follow(want, 0.05, 0.01))
            bus.assert_not_called()
            now[1]["playing"] = True
            self.assertTrue(spot.follow(want, 1, 0.01))
            bus.assert_called_once_with("b", "org.mpris.MediaPlayer2.Player.Seek", "int64 60000000")
            now[1]["at"] = 60
            bus.reset_mock()
            self.assertTrue(spot.follow(want, 1, 0.01))
            bus.assert_not_called()
            now[0]["url"] = "file:///x/a%20b.mp4"
            self.assertTrue(spot.follow({"file": "/x/a b.mp4", "at": 30}, 1, 0.01))
            self.assertEqual(bus.call_args.args[0], "a")

    def test_files(self):
        with mock.patch.object(parcel.shutil, "which", return_value="/x"):
            for app, order in (
                ("org.gnome.Papers.desktop", ["papers", "--page-index=7", "/x/a.pdf"]),
                ("org.kde.okular.desktop", ["okular", "-p", "7", "/x/a.pdf"]),
                ("other.desktop", ["xdg-open", "/x/a.pdf"]),
            ):
                with mock.patch.object(parcel, "opener", return_value=app.lower()):
                    self.assertEqual(parcel.order("/x/a.pdf", 7), order)
            for app, order in (
                ("vlc.desktop", ["vlc", "--start-time=61", "/x/a.mp4"]),
                ("mpv.desktop", ["mpv", "--start=61", "--force-window", "/x/a.mp4"]),
                ("org.gnome.Totem.desktop", ["xdg-open", "/x/a.mp4"]),
            ):
                with mock.patch.object(parcel, "opener", return_value=app.lower()):
                    self.assertEqual(parcel.order("/x/a.mp4", 0, 61.2), order)

    def test_a_document(self):
        with mock.patch.object(
            spot.subprocess, "run", return_value=mock.Mock(stdout="libreoffice-writer.desktop\n")
        ):
            self.assertEqual(
                spot.document("/x/a b.odt", "one two three four"),
                ["libreoffice", "file:///x/a%20b.odt#one%20two%20three%20four|text"],
            )
            for f, t in (
                ("/x/a.pdf", "one two three four"),
                ("/x/a.odt", "one"),
                ("/x/a.odt", None),
            ):
                self.assertIsNone(spot.document(f, t))


if __name__ == "__main__":
    unittest.main()
