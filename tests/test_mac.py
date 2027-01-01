"""The parts of the Mac version that need no Mac. Apple's own parts are stand-ins here, so this says
that Athena asks the right things, not that a Mac answers them."""

import json
import os
import plistlib
import socket
import sqlite3
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

HOME = tempfile.mkdtemp()
os.environ.update(HOME=HOME, ATHENA_HOME=HOME, ATHENA_SYSTEM="mac", XDG_RUNTIME_DIR=HOME + "/run")
import numpy as np

APPLE = (
    "objc",
    "AppKit",
    "Foundation",
    "Quartz",
    "ApplicationServices",
    "AVFoundation",
    "PyObjCTools",
)
for n in APPLE:
    sys.modules[n] = mock.MagicMock()
sys.modules["Foundation"].NSObject = object
from athena.laptop import fit  # noqa: puts everything in its place first
from athena import carry, door, pick
from athena.laptop import motion
from athena.mac import allow, ask, browser, desk, fix, front, local, setup, shortcut, surface, win


class Desk:
    """Two screens, and windows that know where they are, the way Apple's two lists tell it."""

    (
        kCGWindowListOptionIncludingWindow,
        kCGWindowListOptionOnScreenOnly,
        kCGWindowListExcludeDesktopElements,
    ) = 8, 1, 16
    kAXValueCGPointType = 1

    def __init__(self):
        self.w, self.stuck, self.main = {}, False, 7
        self.spaces = [(0, 0, 1440, 900)]

    def add(self, n, title="", pid=7, box=(100, 80, 600, 400), layer=0, **more):
        self.w[n] = {
            "n": n,
            "title": title,
            "pid": pid,
            "box": box,
            "layer": layer,
            "pressed": [],
            **more,
        }
        return n

    def CGWindowListCopyWindowInfo(self, how, n):
        return [
            {
                "kCGWindowNumber": w["n"],
                "kCGWindowOwnerPID": w["pid"],
                "kCGWindowOwnerName": "App",
                "kCGWindowLayer": w["layer"],
                "kCGWindowAlpha": 1,
                "kCGWindowName": w["title"],
                "kCGWindowIsOnscreen": True,
                "kCGWindowSharingState": w.get("sharing", 1),
                "kCGWindowBounds": dict(zip(("X", "Y", "Width", "Height"), w["box"])),
            }
            for w in self.w.values()
            if how != 8 or w["n"] == n
        ]

    def CGGetActiveDisplayList(self, most, a, b):
        return 0, self.spaces, len(self.spaces)

    def CGDisplayBounds(self, s):
        return types.SimpleNamespace(
            origin=types.SimpleNamespace(x=s[0], y=s[1]),
            size=types.SimpleNamespace(width=s[2], height=s[3]),
        )

    def CGPointMake(self, x, y):
        return types.SimpleNamespace(x=x, y=y)

    def CGPreflightScreenCaptureAccess(self):
        return True

    def AXUIElementCreateApplication(self, pid):
        return ("app", pid)

    def AXUIElementSetMessagingTimeout(self, *a):
        pass

    def AXValueCreate(self, kind, p):
        return p

    def AXValueGetValue(self, v, kind, _):
        return True, v

    def AXUIElementCopyAttributeValue(self, e, name, _):
        if e[0] == "app":
            got = {
                "AXWindows": [("win", w["n"]) for w in self.w.values() if w["pid"] == e[1]],
                "AXFocusedWindow": ("win", self.main) if self.main in self.w else None,
            }.get(name)
        elif e[0] == "button":
            got = {"AXEdited": self.w[e[1]].get("edited")}.get(name)
        else:
            w = self.w.get(e[1])
            if not w:
                return -25202, None
            got = {
                "AXPosition": self.CGPointMake(*w["box"][:2]),
                "AXTitle": w["title"],
                "AXFullScreen": w.get("full"),
                "AXCloseButton": ("button", w["n"]),
                "AXDocument": w.get("doc"),
            }.get(name)
        return (0, got) if got is not None else (-25212, None)

    def AXUIElementSetAttributeValue(self, e, name, v):
        if name == "AXPosition" and not self.stuck:
            w = self.w[e[1]]
            w["box"] = (int(v.x), int(v.y), *w["box"][2:])
        return 0

    def AXUIElementPerformAction(self, e, name):
        self.w[e[1]]["pressed"].append(name)
        return 0


class WithDesk(unittest.TestCase):
    def setUp(self):
        self.d = Desk()
        app = mock.MagicMock()
        app.sharedWorkspace().frontmostApplication().processIdentifier.return_value = 7
        for p in (
            mock.patch.object(win, "q", self.d),
            mock.patch.object(win, "ax", self.d),
            mock.patch.object(win, "number", lambda e: e[1] if e else 0),
            mock.patch.object(win, "NSWorkspace", app),
        ):
            p.start()
            self.addCleanup(p.stop)
        win.away.clear()


class Windows(WithDesk):
    def test_out_of_sight_and_back(self):
        h, before = self.d.add(3), (100, 80, 600, 400)
        was = json.loads(json.dumps(win.vanish(h)))  # it is written down, for after a crash
        self.assertEqual(self.d.w[h]["box"], (1439, 899, 600, 400))
        self.assertEqual(win.rect(h), before)  # the card has to know where it belongs
        win.away.clear()  # another program brings it back
        win.appear(was)
        self.assertEqual(win.rect(h), before)

    def test_a_screen_on_the_right(self):
        self.d.spaces = [(0, 0, 1440, 900), (1440, 0, 1920, 1080)]
        win.vanish(self.d.add(3))
        self.assertEqual(self.d.w[3]["box"][:2], (1 - 600, 899))  # it would show on the other one

    def test_stays_when_it_can_not_go(self):
        self.assertIsNone(win.vanish(self.d.add(3, full=True)))
        self.d.stuck = True
        self.assertIsNone(win.vanish(self.d.add(4)))
        self.assertEqual((self.d.w[4]["box"], win.away), ((100, 80, 600, 400), {}))
        self.assertIsNone(win.vanish(99))

    def test_in_front(self):
        self.d.add(1, layer=25)
        self.d.add(5, pid=8)
        self.d.add(6)
        self.d.add(7)
        self.assertEqual(win.front(), 7)  # the one with the keyboard, not the first of that app
        self.d.main = 0
        self.assertEqual(win.front(), 6)
        self.assertEqual(win.windows(), [5, 6, 7])

    def test_closes_with_the_red_button(self):
        self.assertTrue(win.close(self.d.add(3)))
        self.assertEqual(self.d.w[3]["pressed"], ["AXPress"])
        self.assertFalse(win.close(99))

    def test_a_window_that_hides_itself_has_no_picture(self):
        self.assertIsNone(win.picture(self.d.add(3, sharing=0)))

    def test_only_the_same_page_is_closed(self):
        h = self.d.add(7, "Another page")
        with (
            mock.patch.object(win, "keys") as keys,
            mock.patch.object(win, "held", lambda: False),
            mock.patch.object(win, "activate"),
        ):
            self.assertFalse(win.close_tab(h, "A page", pick.bare))
            keys.assert_not_called()
            self.d.w[h]["title"] = "A page"
            self.assertTrue(win.close_tab(h, "A page", pick.bare))
            keys.assert_called_once_with(13, 0x100000)


class Front(WithDesk):
    def ask(self, h, app, cls, **said):
        ctx = {"window": h, "pid": 7, "app_id": app, "wm_class": cls, "title": self.d.w[h]["title"]}
        with (
            mock.patch.object(browser, "front", lambda a: said),
            mock.patch.object(allow, "may_ask", lambda a, ask=False: True),
        ):
            return ctx, front.inside(ctx)

    def test_page(self):
        h = self.d.add(3, "News")
        ctx, got = self.ask(
            h,
            "com.apple.Safari",
            "safari",
            url="https://example.com/n",
            title="News",
            private=False,
        )
        self.assertEqual(got["url"], "https://example.com/n")
        self.assertTrue(pick.is_browser("safari"))
        self.assertFalse(pick.private({**ctx, **got}, got))

    def test_private(self):
        ctx, got = self.ask(
            self.d.add(3, "Secret"),
            "com.google.Chrome",
            "google-chrome",
            url="https://example.com/s",
            title="Secret",
            private=True,
        )
        self.assertTrue(pick.private(ctx, got))

    def test_document(self):
        f = Path(HOME) / "my notes.txt"
        f.write_text("x")
        _, got = self.ask(
            self.d.add(3, "my notes.txt", doc=f.as_uri(), edited=True),
            "com.apple.TextEdit",
            "textedit",
        )
        self.assertEqual((got["url"], got["undo"]), (f.as_uri(), True))

    def test_finder(self):
        self.assertEqual(
            front.chosen("file:///Users/me/a%20b.txt\nfile:///Users/me/c/\n=file:///Users/me/"),
            (["/Users/me/a b.txt", "/Users/me/c"], "/Users/me"),
        )
        self.assertEqual(front.chosen("="), ([], ""))

    def test_player(self):
        self.assertEqual(
            front.player(front.SPOTIFY, "playing\n12,5\nSong\nspotify:track:abc"),
            {
                "name": "spotify",
                "at": 12.5,
                "url": "https://open.spotify.com/track/abc",
                "title": "Song",
                "playing": True,
            },
        )
        self.assertEqual(front.player(front.MUSIC, "paused\nmissing value\nSong\n")["at"], 0)

    def test_system_files_stay(self):
        self.assertTrue(
            "/System/Library/x".startswith(pick.SYSTEM) and "/private/var/x".startswith(pick.SYSTEM)
        )
        self.assertFalse(f"{HOME}/x".startswith(tuple(p for p in pick.SYSTEM)))


class Programs(WithDesk):
    """The programs' answers are made up: this says what Athena asks and makes of them, not that
    they answer so."""

    def inside(self, app, cls, title, said="", **more):
        h = self.d.add(3, title, **more)
        asked = []

        def script(text, *a, **k):
            asked.append(text)
            return said

        ctx = {"window": h, "pid": 7, "app_id": app, "wm_class": cls, "title": title}
        with (
            mock.patch.object(browser, "script", script),
            mock.patch.object(allow, "may_ask", lambda a, ask=False: True),
        ):
            return front.inside(ctx), asked

    def test_the_questions_are_whole(self):
        for app in ask.QUESTIONS:
            q = ask.question(app)
            self.assertIn(app, q)
            self.assertEqual((q.count("("), q.count('"') % 2), (q.count(")"), 0), app)

    def test_page_and_sheet(self):
        f = Path(HOME) / "Plan.docx"
        f.write_text("x")
        got, _ = self.inside(ask.WORD, "microsoft word", "Plan.docx", "true\n12", doc=f.as_uri())
        self.assertEqual((got["url"], got["page"], got["undo"]), (f.as_uri(), 12, True))
        self.assertEqual(
            self.inside(ask.NUMBERS, "numbers", "Costs", "false\nMay")[0]["sheet"], "May"
        )
        self.assertEqual(
            self.inside(
                ask.PHOTOSHOP, "adobe photoshop 2026", "cat.psd @ 50%", "false\n/Users/me/cat.psd"
            )[0]["file"],
            "/Users/me/cat.psd",
        )
        for said in ("false\nmissing value", "false\n", ""):
            self.assertNotIn("page", self.inside(ask.KEYNOTE, "keynote", "Talk", said)[0])

    def test_preview(self):
        for t, n in (
            ("notes.pdf – Page 3 of 10", 3),
            ("notes.pdf (page 3 of 10)", 3),
            ("page 3 of my life.pdf", None),
            ("notes.pdf", None),
        ):
            self.assertEqual(front.page_of(t), n, t)

    def test_a_note(self):
        got, _ = self.inside(ask.NOTES, "notes", "Notes", "Milk\nMilk\nand bread")
        self.assertEqual((got["subject"], got["text"]), ("Milk", "Milk\nand bread"))
        got, _ = self.inside(ask.NOTES, "notes", "Notes", "locked")
        self.assertTrue(got["locked"])
        with mock.patch.object(pick, "inside", lambda *_: got):
            self.assertEqual(
                pick.choices({"wm_class": "notes", "title": "Notes", "shot": __file__}, [], [])[0][
                    "send"
                ],
                "none",
            )

    def test_a_mail(self):
        said = "Inbox – 3 messages\nLunch\nAt one?\nBye"
        got, _ = self.inside(ask.MAIL, "mail", "Inbox – 3 messages", said)
        self.assertEqual((got["subject"], got["text"]), ("Lunch", "At one?\nBye"))
        # another window than the one with the picked mail
        self.assertNotIn("subject", self.inside(ask.MAIL, "mail", "New Message", said)[0])

    def test_only_when_allowed(self):
        with (
            mock.patch.object(allow, "may_ask", lambda a, ask=False: None),
            mock.patch.object(browser, "script") as script,
        ):
            self.assertEqual(ask.about(ask.WORD), {})
            script.assert_not_called()
        self.assertEqual(self.inside("com.example.other", "other", "x", "true\n5")[1], [])

    def test_unsaved_code(self):
        own = fix.SUPPORT / "Code"
        f = Path(HOME) / "a.py"
        f.write_text("old")
        (own / "Backups/1/file").mkdir(parents=True)
        (own / "Backups/1/file/x").write_text(f.as_uri() + ' {"mtime":1}\nnew')
        got, _ = self.inside(
            "com.microsoft.VSCode", "code", "a.py — proj", doc=f.as_uri(), edited=True
        )
        self.assertEqual((got["url"], got["text"]), (f.as_uri(), "new"))


class Browsers(unittest.TestCase):
    def test_answers(self):
        with mock.patch.object(
            browser, "script", lambda *a, **k: "https://x.org/?a=1\nA title\nincognito"
        ):
            self.assertEqual(
                browser.front("com.google.Chrome"),
                {"url": "https://x.org/?a=1", "title": "A title", "private": True},
            )
        with mock.patch.object(browser, "script", lambda *a, **k: None):
            self.assertEqual(browser.front("com.google.Chrome"), {})
        self.assertEqual(browser.front("com.example.other"), {})

    def test_new_window(self):
        nasty = 'https://x.org/"&do shell script "x"'
        cmd = browser.window(nasty, which="com.apple.Safari")
        self.assertEqual(cmd[-1], nasty)
        self.assertNotIn(nasty, cmd[2])  # an address is never part of the script
        self.assertEqual(
            browser.window("https://x.org", True, "com.google.Chrome")[-1], "--app=https://x.org"
        )
        self.assertEqual(
            browser.window("https://x.org", which="com.example.other"),
            ["xdg-open", "https://x.org"],
        )

    def test_history(self):
        d = fix.SUPPORT / "Google/Chrome/Default"
        d.mkdir(parents=True)
        with sqlite3.connect(d / "History") as db:
            db.execute("create table urls (url, title, last_visit_time)")
            db.execute(
                "insert into urls values ('https://example.com/h', 'My page', 13000000000000000)"
            )
        self.assertEqual(
            pick.from_history("My page - Google Chrome", cls="google-chrome")["url"],
            "https://example.com/h",
        )
        for other in ("safari", "firefox", "brave"):
            self.assertIsNone(pick.from_history("My page", cls=other), other)


class Card(unittest.TestCase):
    def test_corners(self):
        """The sheet is put exactly where motion.py wants its corners, seen from the other end
        up."""
        s = surface.Surface()
        s.area, s.size = (100, 50, 1440, 900), (600, 400)
        want = motion.corners(700, 420, 300, 200, (12, -20, 4))
        m = np.array(surface.bend(s.size, s.corners(want))).reshape(4, 4)
        for (x, y), (a, b) in zip(((0, 400), (600, 400), (600, 0), (0, 0)), want):
            px, py, _, w = np.array([x, y, 0, 1]) @ m  # what Core Animation does with a transform
            self.assertAlmostEqual(px / w + 100, a, delta=0.05)
            self.assertAlmostEqual(900 - py / w + 50, b, delta=0.05)


class Small(unittest.TestCase):
    def test_shortcuts(self):
        self.assertEqual(shortcut.read("Ctrl+Option+G"), (0x1800, 5))
        self.assertEqual(shortcut.read("cmd+shift+f5"), (0x300, 96))
        self.assertEqual(shortcut.word("alt+control+g"), "Ctrl+Option+G")
        for bad in ("G", "Option+G", "Shift+G", "", None, "Hyper+G"):
            self.assertIsNone(shortcut.read(bad), bad)
        self.assertEqual(len(set(shortcut.KEYS.values())), len(shortcut.KEYS))

    def test_socket(self):
        path = os.path.join(HOME, "a.sock")
        local.listen(path).close()
        srv = local.listen(path)  # the old file is no hindrance
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        with local.Socket(local.LOCAL) as s:
            s.connect(path)
        srv.close()

    def test_keeps_the_line_alive_without_linux(self):
        """Python on the Mac has no TCP_KEEPIDLE but the same under another name."""
        fake = types.SimpleNamespace(
            **{k: getattr(socket, k) for k in dir(socket) if k.isupper() and k != "TCP_KEEPIDLE"},
            TCP_KEEPALIVE=0x10,
        )
        self.assertEqual(getattr(fake, "TCP_KEEPIDLE", None) or fake.TCP_KEEPALIVE, 0x10)
        self.assertNotIn("(socket.TCP_KEEPIDLE", Path(carry.__file__).read_text())

    def test_programs_are_only_shown(self):
        f = Path(HOME) / "nice.command"
        f.write_text("x")
        with mock.patch.object(desk, "run", return_value=True) as run:
            desk.open(str(f))
            self.assertEqual(run.call_args[0][1], "-R")
            desk.open("https://x.org")
            self.assertEqual(run.call_args[0], ("/usr/bin/open", "https://x.org"))
            run.reset_mock()
            self.assertFalse(desk.open("/nowhere"))
            run.assert_not_called()

    def test_clipboard(self):
        p = mock.MagicMock()
        with mock.patch.object(win, "NSPasteboard", mock.MagicMock(generalPasteboard=lambda: p)):
            p.types.return_value = ["public.utf8-plain-text"]
            p.stringForType_.return_value = "hello"
            self.assertEqual(win.copied(HOME, 1), {"clip_text": "hello"})
            p.types.return_value = ["public.utf8-plain-text", "org.nspasteboard.ConcealedType"]
            self.assertEqual(win.copied(HOME, 1), {})

    def test_setup_and_away_again(self):
        (setup.SUPPORT / "Google/Chrome").mkdir(parents=True, exist_ok=True)
        setup.browsers()
        setup.start(True)
        note = setup.SUPPORT / "Google/Chrome/NativeMessagingHosts/in.grabthrow.host.json"
        said = json.loads(note.read_text())
        self.assertTrue(os.access(said["path"], os.X_OK))
        self.assertFalse((setup.SUPPORT / "Vivaldi").exists())
        self.assertTrue(plistlib.loads(setup.AGENT.read_bytes())["RunAtLoad"] and setup.starts())
        setup.remove()
        self.assertFalse(note.exists() or setup.starts())

    def test_only_what_is_missing(self):
        with mock.patch.dict(
            allow.ALL,
            {
                "access": lambda: True,
                "screen": lambda: False,
                "camera": lambda: 1 / 0,
                "scripts": lambda: True,
                "network": lambda: False,
            },
            clear=True,
        ):
            self.assertEqual(allow.missing(), ["screen", "network"])
        said = mock.MagicMock(stdout='a warning\n["screen"]\n')
        with mock.patch.object(setup.subprocess, "run", return_value=said):
            self.assertEqual(setup.missing(), [("screen", "Screen Recording")])

    def test_name_on_the_wifi(self):
        (Path(os.environ["ATHENA_DOOR"]).parent).mkdir(parents=True, exist_ok=True)
        with mock.patch.object(
            fix.subprocess, "run", return_value=mock.MagicMock(stdout="Mei-MacBook\n")
        ):
            self.assertEqual(fix.bonjour(), "Mei-MacBook")


if __name__ == "__main__":
    unittest.main()
