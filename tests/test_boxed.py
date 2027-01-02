"""Browsers from the Snap store and from Flathub, each with a home folder made up for it."""

import json, os, socket, sqlite3, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
from athena import HERE, boxed, bring, chat, parcel, pick, undo

ROOT = HERE.parent
# the browser: (its folder in the home, a folder that is there once it has run)
BOXES = {
    "Snap Chromium": ("snap/chromium", "common/chromium"),
    "Snap Brave": ("snap/brave", "current/.config/BraveSoftware/Brave-Browser"),
    "Snap Vivaldi": ("snap/vivaldi", "current/.config/vivaldi"),
    "Flatpak Chrome": (".var/app/com.google.Chrome", "config/google-chrome"),
    "Flatpak Chromium": (".var/app/org.chromium.Chromium", "config/chromium"),
    "Flatpak Brave": (".var/app/com.brave.Browser", "config/BraveSoftware/Brave-Browser"),
    "Flatpak Edge": (".var/app/com.microsoft.Edge", "config/microsoft-edge"),
    "Flatpak Vivaldi": (".var/app/com.vivaldi.Vivaldi", "config/vivaldi"),
    "Flatpak Firefox": (".var/app/org.mozilla.firefox", ".mozilla"),
    "Flatpak LibreWolf": (".var/app/io.gitlab.librewolf-community", ".librewolf"),
}
FOXES = ("Flatpak Firefox", "Flatpak LibreWolf")


class Home(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name)

    def files(self):
        return {str(f.relative_to(self.home)) for f in self.home.rglob("*") if f.is_file()}


class Helper(Home):
    def test_each_box_gets_a_helper_it_can_start(self):
        for name, (box, profile) in BOXES.items():
            with self.subTest(name):
                home = self.home / name
                (home / box / profile).mkdir(parents=True)
                (to,) = boxed.setup(home)
                note = json.loads((to / "in.grabthrow.host.json").read_text())
                self.assertEqual(to.parent, home / box / profile)
                # nothing outside its box: it couldn't read it
                self.assertTrue(Path(note["path"]).is_relative_to(home / box))
                self.assertTrue(os.access(note["path"], os.X_OK))
                self.assertEqual("allowed_extensions" in note, name in FOXES)
                self.assertEqual("allowed_origins" in note, name not in FOXES)
                boxed.remove(home)
                self.assertEqual([f for f in home.rglob("*") if f.is_file()], [])

    def test_the_add_on_is_the_one_that_may_ask(self):
        """The same names as install.sh gives the browsers that aren't in a box."""
        said = (ROOT / "install.sh").read_text()
        self.assertIn(json.dumps(boxed.CHROME)[1:-1], said)
        self.assertIn(json.dumps(boxed.FIREFOX)[1:-1], said)

    def test_nothing_is_made_for_a_browser_that_is_not_here(self):
        (self.home / "snap/firefox/common/.mozilla").mkdir(parents=True)
        # a Flatpak Firefox that keeps its profile somewhere else must not find a new .mozilla
        (self.home / ".var/app/org.mozilla.firefox/config/mozilla").mkdir(parents=True)
        self.assertEqual(boxed.setup(self.home), [])
        self.assertEqual(self.files(), set())
        self.assertFalse((self.home / ".var/app/org.mozilla.firefox/.mozilla").exists())

    def test_a_link_left_there_is_not_followed(self):
        to = self.home / boxed.SNAPS["chromium"]
        to.mkdir(parents=True)
        mine = self.home / "letter.txt"
        mine.write_text("mine")
        (to / "in.grabthrow.host.py").symlink_to(mine)
        (to / "in.grabthrow.host.json.new").symlink_to(mine)
        boxed.setup(self.home)
        boxed.setup(self.home)  # and twice does no harm
        self.assertEqual(mine.read_text(), "mine")
        self.assertFalse((to / "in.grabthrow.host.py").is_symlink())


class Asking(Home):
    def setUp(self):
        super().setUp()
        self.run = self.home / "run"
        p = mock.patch.object(pick, "RUN", self.run / "grab-throw")
        p.start()
        self.addCleanup(p.stop)

    def browser(self, runtime, tabs):
        """The helper of a box, started as the browser would, with the add-on behind it."""
        (self.home / "snap/chromium/common").mkdir(parents=True, exist_ok=True)
        (to,) = boxed.setup(self.home)
        p = subprocess.Popen(
            [str(to / "in.grabthrow.host.py"), "chrome-extension://abc/"],
            env={"XDG_RUNTIME_DIR": str(runtime), "PATH": os.environ["PATH"]},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )

        def addon():
            while h := p.stdout.read(4):
                p.stdout.read(int.from_bytes(h, sys.byteorder))
                a = json.dumps(tabs).encode()
                p.stdin.write(len(a).to_bytes(4, sys.byteorder) + a)
                p.stdin.flush()

        t = threading.Thread(target=addon, daemon=True)
        t.start()

        def end():
            p.kill()
            p.wait()
            t.join()
            p.stdin.close()
            p.stdout.close()

        self.addCleanup(end)
        until = time.time() + 5
        while not (s := list(runtime.glob("grab-throw/*.sock"))) and time.time() < until:
            time.sleep(0.02)
        return p, s[0]

    def test_the_tabs_of_a_snap(self):
        p, s = self.browser(self.run / "snap.chromium", [{"id": 4}])
        (t,) = pick.chrome_tabs()
        self.assertEqual((t["id"], t["sock"]), (4, str(s)))
        self.assertIn(os.getpid(), t["browser"])  # who started the helper

    def test_a_number_from_inside_a_flatpak(self):
        """In there the helper may be number 7. Whose tab it is must come from the system."""
        p, s = self.browser(self.run / "app/com.google.Chrome", [{"id": 5}])
        s = s.rename(s.with_name("chrome-7.sock"))
        self.assertIn(os.getpid(), pick.chrome_tabs()[0]["browser"])

    def test_only_browsers_are_asked(self):
        for where, asked in (
            ("grab-throw", True),
            ("snap.chromium/grab-throw", True),
            ("app/org.mozilla.firefox/grab-throw", True),
            ("snap.some-game/grab-throw", False),
            ("app/org.example.Game/grab-throw", False),
        ):
            (self.run / where).mkdir(parents=True)
            s = self.run / where / "chrome-1.sock"
            s.touch()
            self.assertEqual(s in boxed.sockets(pick.RUN), asked, where)

    def test_what_a_crash_left_is_cleared(self):
        d = self.run / "snap.brave/grab-throw"
        d.mkdir(parents=True)
        with socket.socket(socket.AF_UNIX) as c:
            c.bind(str(d / "chrome-9.sock"))
        self.assertEqual(pick.chrome_tabs(), [])
        self.assertEqual(list(d.iterdir()), [])


class Address(Home):
    """Without the add-on and when the window says nothing: the newest visit with this title."""

    def visit(self, profile, fox):
        profile.mkdir(parents=True)
        db = sqlite3.connect(profile / ("places.sqlite" if fox else "History"))
        table, when = ("moz_places", "last_visit_date") if fox else ("urls", "last_visit_time")
        db.execute(f"create table {table} (url, title, {when})")
        db.execute(
            f"insert into {table} values ('https://example.com/a', 'A page', 13400000000000000)"
        )
        db.commit()
        db.close()

    def test_every_profile_folder_is_known(self):
        kinds = {n: (f"{b}/{p}", n in FOXES) for n, (b, p) in BOXES.items()}
        kinds["Flatpak Firefox"] = (".var/app/org.mozilla.firefox/.mozilla/firefox", True)
        kinds["Flatpak Firefox, newer"] = (
            ".var/app/org.mozilla.firefox/config/mozilla/firefox",
            True,
        )
        kinds["Snap Firefox"] = ("snap/firefox/common/.mozilla/firefox", True)
        kinds["Snap Firefox, newer"] = ("snap/firefox/common/.config/mozilla/firefox", True)
        kinds["Firefox, newer"] = (".config/mozilla/firefox", True)
        for name, (where, fox) in kinds.items():
            with self.subTest(name):
                home = self.home / name
                self.visit(home / where / "Default", fox)
                word = name.lower().split(",")[0].split(" ")[-1]
                cls = {
                    "chrome": "com.google.chrome",
                    "edge": "com.microsoft.edge",
                }.get(word, word)
                self.assertTrue(pick.is_browser(cls), cls)
                got = pick.from_history("A page", home, cls)
                self.assertEqual((got or {}).get("url"), "https://example.com/a")
                # and another browser's window never gets it
                other = "vivaldi" if fox or word != "vivaldi" else "chromium"
                self.assertIsNone(pick.from_history("A page", home, other))


class ComingBack(Home):
    def opens(self, default, url="https://x.org", app=False):
        with (
            mock.patch.object(boxed, "SNAP_BIN", self.home / "snapbin"),
            mock.patch.object(boxed, "FLATPAK_BIN", self.home / "flatbin"),
            mock.patch.object(bring.subprocess, "run", return_value=mock.Mock(stdout=default)),
            mock.patch.object(Path, "home", lambda: self.home),
            mock.patch.dict(os.environ, PATH=str(self.home / "bin")),
        ):
            return [a.replace(str(self.home) + "/", "") for a in bring.window(url, app)]

    def has(self, *programs):
        for p in programs:
            f = self.home / p
            f.parent.mkdir(exist_ok=True)
            f.write_text("#!/bin/sh\n")
            f.chmod(0o755)

    def test_the_browser_in_the_box_opens_it(self):
        """Also when the same browser is here as a package, where other tabs are."""
        self.has("bin/firefox", "bin/google-chrome", "snapbin/firefox", "snapbin/brave")
        self.has("snapbin/vivaldi.vivaldi-stable")
        self.has(*(f"flatbin/{a}" for a in boxed.FLATPAKS))
        for default, first in (
            ("firefox_firefox.desktop\n", "snapbin/firefox"),
            ("brave_brave.desktop\n", "snapbin/brave"),
            ("vivaldi_vivaldi-stable.desktop\n", "snapbin/vivaldi.vivaldi-stable"),
            ("firefox.desktop\n", "bin/firefox"),
            *((f"{a}.desktop\n", f"flatbin/{a}") for a in boxed.FLATPAKS),
        ):
            self.assertEqual(
                self.opens(default), [first, "--new-window", "https://x.org"], default
            )

    def test_an_app_opens_in_a_boxed_chrome(self):
        self.has("flatbin/com.google.Chrome")
        for url, app in (("https://web.whatsapp.com/", True), (chat.COMPOSE, False)):
            self.assertEqual(
                self.opens("org.mozilla.firefox.desktop", url, app)[0], "flatbin/com.google.Chrome"
            )

    def test_a_browser_that_went_away(self):
        self.assertEqual(
            self.opens("com.brave.Browser.desktop"), ["xdg-open", "https://x.org"]
        )

    def test_undo_finds_a_boxed_firefox(self):
        self.has("flatbin/org.mozilla.firefox")
        with (
            mock.patch.object(boxed, "FLATPAK_BIN", self.home / "flatbin"),
            mock.patch.object(undo.shutil, "which", lambda *_: None),
        ):
            self.assertEqual(
                undo.order({"link": "https://x.org", "fox": True}),
                [str(self.home / "flatbin/org.mozilla.firefox"), "--new-window", "https://x.org"],
            )

    def test_a_pdf_is_handed_to_a_flatpak_by_the_desktop(self):
        with (
            mock.patch.object(parcel.shutil, "which", lambda n: "/usr/bin/" + n),
            mock.patch.object(parcel, "opener", return_value="org.mozilla.firefox.desktop\n"),
        ):
            self.assertEqual(parcel.order("/x/a.pdf", 7), ["xdg-open", "/x/a.pdf"])


if __name__ == "__main__":
    unittest.main()
