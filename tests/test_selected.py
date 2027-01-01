"""What is picked in Files (Nautilus). The desktop's own reading service is a stand-in, as in
test_programs.py, which has the other file managers."""

import tempfile, unittest
from pathlib import Path
from urllib.parse import quote

from tests.test_programs import Thing, part


class Files(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name)
        for f in ("trip/a.jpg", "trip/b.jpg", "trip/a b.jpg", "copy/trip/a.jpg", "work/plan.txt"):
            (self.home / f).parent.mkdir(parents=True, exist_ok=True)
            (self.home / f).write_text(f)
        self.m = part("selected")
        self.m.GLib.Variant = lambda kind, what: what

    def at(self, name):
        return str(self.home / name)

    def ask(self, title, picked=(), label="", open=("trip",), front=True, app="org.gnome.Nautilus"):
        cells = [Thing("table cell", n, on=("selected",)) for n in picked]
        other = Thing("table cell", "not picked.jpg")
        side = Thing("list", "", Thing("list item", "Home", on=("selected",)))
        inner = [
            side,
            Thing("table", "", *cells, other),
            *([Thing("label", label)] if label else []),
        ]
        frame = Thing("frame", title, *inner, on=("active",) if front else ())
        behind = Thing("frame", "Another", Thing("table cell", "x.txt", on=("selected",)))
        self.m.Atspi.get_desktop = lambda _: Thing(
            "desktop", "", Thing("application", app, behind, frame)
        )
        get = self.m.Gio.bus_get_sync.return_value.call_sync.return_value.unpack
        get.return_value = ({":1": ["file://" + quote(self.at(d)) for d in open]},)
        return self.m.main(title)

    def test_picked_files(self):
        self.assertEqual(
            self.ask("trip", ["a.jpg", "a b.jpg"], "2 items selected"),
            {"paths": [self.at("trip/a.jpg"), self.at("trip/a b.jpg")], "missing": 0},
        )

    def test_what_is_scrolled_away_is_told(self):
        r = self.ask("trip", ["a.jpg"], "1,203 items selected (1.2 GB)")
        self.assertEqual((r["paths"], r["missing"]), ([self.at("trip/a.jpg")], 1202))

    def test_nothing_picked_is_the_open_folder(self):
        r = self.ask("trip", open=("work", "trip"))
        self.assertEqual(r, {"paths": [], "missing": 0, "folder": self.at("trip")})
        r = self.ask("trip", open=("trip", "copy/trip"))
        self.assertIsNone(r["folder"], "two have this name, so none is guessed")

    def test_picked_but_not_to_be_read(self):
        """An icon view that says how many, not which."""
        r = self.ask("trip", label="3 items selected")
        self.assertEqual((r["paths"], r["missing"]), ([], 3))

    def test_the_same_name_in_two_open_folders(self):
        for open in (("copy/trip", "work", "trip"), ("trip", "copy/trip")):
            r = self.ask("trip", ["b.jpg"], open=open)
            self.assertEqual(r["paths"], [self.at("trip/b.jpg")])

    def test_the_folder_in_the_title_wins(self):
        (self.home / "work/a.jpg").write_text("another")
        r = self.ask("work", ["a.jpg"], open=("trip", "work"))
        self.assertEqual(r["paths"], [self.at("work/a.jpg")])

    def test_a_file_that_is_in_none_of_them(self):
        """Search results, or Files shows a name without its ending."""
        self.assertEqual(self.ask("trip", ["gone.jpg"]), {"paths": [], "missing": 1})

    def test_only_folders_on_this_computer(self):
        self.ask("trip")
        get = self.m.Gio.bus_get_sync.return_value.call_sync.return_value.unpack
        get.return_value = ({":1": ["sftp://server/trip", "trash:///", "file:///a%20b"]},)
        self.assertEqual(self.m.folders(), ["/a b"])

    def test_which_window(self):
        r = self.ask("trip", ["a.jpg"], front=False)
        self.assertEqual(r["paths"], [self.at("trip/a.jpg")], "then the title says which")
        r = self.ask("trip", ["a.jpg"], app="gedit")
        self.assertEqual(r["paths"], [], "another program's table is no list of files")

    def test_how_many(self):
        for said, n in (
            ("“a.jpg” selected (2 MB)", 1),
            ("2 folders selected (containing 9 items), 3 other items selected", 5),
            ("1 folder selected", 1),
            ("12 items", 0),
        ):
            self.assertEqual(self.m.count(said), n, said)


class Places(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.top = Path(d.name)
        for f in ("a/trip", "b/c/trip", "node_modules/trip", "a/.hidden/trip", ".local/trip"):
            (self.top / f).mkdir(parents=True)
        (self.top / "link").symlink_to(self.top / "a")
        self.m = part("selected")

    def test_every_folder_with_this_name(self):
        out, whole = self.m.called("trip", [str(self.top), "/nowhere"], self.m.time.time() + 5)
        self.assertEqual(
            (sorted(out), whole), ([str(self.top / f) for f in ("a/trip", "b/c/trip")], True)
        )

    def test_out_of_time(self):
        self.assertEqual(self.m.called("trip", [str(self.top)], 0), ([], False))

    def test_what_the_title_says(self):
        say = lambda t: self.m.places(t, home="/home/me")
        self.assertEqual(say("Home - Thunar"), (["/home/me"], "Home"))
        self.assertEqual(say("me"), (["/home/me"], "me"))
        self.assertEqual(say("/mnt/disk/trip/"), (["/mnt/disk/trip/"], "trip"))
        self.assertEqual(say("trip — Dolphin"), ([], "trip"))


if __name__ == "__main__":
    unittest.main()
