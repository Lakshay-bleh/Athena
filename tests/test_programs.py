"""What goes along from the programs of a Linux desktop. The desktop's own reading service is a
stand-in here, so this says what Athena makes of its answers, not that each program gives them."""

import importlib.util, json, os, sqlite3, sys, tempfile, types, unittest
from pathlib import Path
from unittest import mock

from athena import HERE, bring, chat, parcel, pick, programs, spot


class Thing:
    """One part of a window, the way the reading service tells it."""

    def __init__(
        self,
        role,
        name="",
        *inner,
        on=(),
        size=(10, 10),
        text=None,
        picked=None,
        caret=0,
        columns=0,
        **page,
    ):
        (
            self.role,
            self.name,
            self.inner,
            self.on,
            self.size,
            self.text,
            self.picked,
            self.caret,
            self.columns,
            self.page,
        ) = role, name, list(inner), {"showing", *on}, size, text, picked, caret, columns, page
        for i in self.inner:
            i.above = self

    def get_role_name(self):
        return self.role

    def get_name(self):
        return self.name

    def get_description(self):
        return ""

    def get_child_count(self):
        return len(self.inner)

    def get_child_at_index(self, i):
        return self.inner[i]

    def get_index_in_parent(self):
        return next(i for i, c in enumerate(self.above.inner) if c is self)

    def get_state_set(self):
        return types.SimpleNamespace(contains=lambda s: s in self.on)

    def get_extents(self, _):
        return types.SimpleNamespace(width=self.size[0], height=self.size[1])

    def get_document_attribute_value(self, k):
        return self.page.get(k)

    def get_process_id(self):
        return 7


class Wrong(Exception):
    pass


def words(o):
    if o.text is None:
        raise Wrong
    return o.text


def columns(o):
    if not o.columns:
        raise Wrong
    return o.columns


def part(name):
    """front.py or selected.py with the stand-in in the place of the reading service."""
    text = types.SimpleNamespace(
        get_text=lambda o, a, b: words(o)[a:b],
        get_character_count=lambda o: len(words(o)),
        get_caret_offset=lambda o: o.caret,
        get_n_selections=lambda o: int(words(o) is not None and bool(o.picked)),
        get_selection=lambda o, n: types.SimpleNamespace(
            start_offset=o.picked[0], end_offset=o.picked[1]
        ),
    )
    states = types.SimpleNamespace(
        **{
            k.upper(): k
            for k in ("showing", "selected", "active", "focused", "sensitive", "multi_line")
        }
    )
    atspi = types.SimpleNamespace(
        StateType=states,
        Text=text,
        Table=types.SimpleNamespace(get_n_columns=columns),
        CoordType=types.SimpleNamespace(WINDOW=1),
    )
    repo = types.ModuleType("gi.repository")
    repo.Atspi, repo.Gio, repo.GLib = atspi, mock.MagicMock(), types.SimpleNamespace(Error=Wrong)
    gi = types.ModuleType("gi")
    gi.require_version, gi.repository = lambda *a: None, repo
    with mock.patch.dict(sys.modules, {"gi": gi, "gi.repository": repo}):
        spec = importlib.util.spec_from_file_location("part_" + name, HERE / f"{name}.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    return m


class Managers(unittest.TestCase):
    """Nemo, Caja, Thunar and Dolphin don't say which folder is open."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name) / "me"
        for f in ("trip/a.jpg", "trip/b.jpg", "work/trip/x.txt", "music/one.mp3"):
            (self.home / f).parent.mkdir(parents=True, exist_ok=True)
            (self.home / f).write_text(f)
        self.m = part("selected")

    def ask(self, title, *lists):
        return self.m.elsewhere(Thing("frame", title, *lists), title, 0, str(self.home))

    def side(self):
        return Thing(
            "tree table", "", Thing("table cell", "Home", on=("selected",)), size=(150, 500)
        )

    def icons(self, *names, picked=()):
        return Thing(
            "layered pane",
            "",
            *(Thing("icon", n, on=("selected",) if n in picked else ()) for n in names),
            size=(700, 500),
        )

    def test_picked_files(self):
        got = self.ask("trip", self.side(), self.icons("a.jpg", "b.jpg", picked=("b.jpg",)))
        self.assertEqual(
            (got["paths"], got["missing"], got["folder"]),
            ([str(self.home / "trip/b.jpg")], 0, None),
        )

    def test_the_whole_folder(self):
        self.assertEqual(
            self.ask("trip - Thunar", self.side(), self.icons("a.jpg", "b.jpg"))["folder"],
            str(self.home / "trip"),
        )

    def test_rows_with_columns(self):
        """The size and the kind stand in the row too, and a scrolled-out file is picked all the
        same."""
        cell = lambda t, on: Thing("table cell", t, on=("selected",) if on else ())
        table = Thing(
            "tree table",
            "",
            *(
                cell(t, n)
                for n, row in enumerate((("a.jpg", "3 kB", "Image"), ("b.jpg", "4 kB", "Image")))
                for t in row
            ),
            size=(700, 500),
            columns=3,
        )
        table.inner[3].on.discard("showing")
        self.assertEqual(self.ask("trip", table)["paths"], [str(self.home / "trip/b.jpg")])

    def test_the_title_tells_the_path(self):
        self.assertEqual(
            self.ask(f"trip - {self.home}/work/trip", self.icons("x.txt", picked=("x.txt",)))[
                "paths"
            ],
            [str(self.home / "work/trip/x.txt")],
        )

    def test_no_guess(self):
        """Two folders fit, or none does: the person hears it, and no file goes."""
        for f in ("a.jpg", "b.jpg"):
            (self.home / "work/trip" / f).write_text("other")
        got = self.ask("trip", self.icons("a.jpg", "b.jpg", picked=("a.jpg",)))
        self.assertEqual((got["paths"], got["missing"]), ([], 1))
        self.assertEqual(
            self.ask("trip", self.icons("a.jpg", "gone.jpg", picked=("a.jpg", "gone.jpg")))[
                "missing"
            ],
            2,
        )
        with mock.patch.object(self.m, "called", return_value=([str(self.home / "trip")], False)):
            # not every place was looked at
            self.assertEqual(self.ask("trip", self.icons("a.jpg", picked=("a.jpg",)))["missing"], 1)

    def test_which_programs(self):
        for c in (
            "org.gnome.nautilus",
            "nemo",
            "org.kde.dolphin",
            "dolphin",
            "thunar",
            "caja",
            "pcmanfm-qt",
        ):
            self.assertTrue(pick.MANAGERS.search(c), c)
        for c in ("nemo-desktop", "dolphin-emu", "firefox"):
            self.assertFalse(pick.MANAGERS.search(c), c)


class Front(unittest.TestCase):
    def look(self, *inner, office=False):
        m = part("front")
        m.OFFICE = office
        url = m.look(Thing("frame", "x", *inner, size=(100, 100)))
        return m, url

    def test_office_page(self):
        for t, n in (
            ("Page 3 of 10", 3),
            ("Seite 12 von 340", 12),
            ("Page 3 (iii) of 10", 3),
            ("Slide 2 of 5", 2),
            ("12 words, 80 characters", None),
            ("Sheet", None),
        ):
            self.assertEqual(
                self.look(Thing("status bar", "", Thing("label", t)), office=True)[0].PAGE[0], n, t
            )
        self.assertIsNone(
            self.look(Thing("status bar", "", Thing("label", "Page 3 of 10")))[0].PAGE[0]
        )

    def test_the_line(self):
        t = "one\ntwo\nthree"
        m, _ = self.look(
            Thing("text", "", on=("multi_line", "focused"), text=t, caret=5, size=(90, 90))
        )
        self.assertEqual((m.SAID["line"], m.SAID["text"]), (2, t))

    def test_marked_words(self):
        m, url = self.look(
            Thing(
                "document web",
                "",
                Thing(
                    "section",
                    "",
                    Thing("paragraph", "", text="these are the words I mean", picked=(10, 26)),
                ),
                DocURL="https://example.com/a",
            )
        )
        self.assertEqual((url, m.SAID["marked"]), ("https://example.com/a", "the words I mean"))


class Places(unittest.TestCase):
    def item(self, name):
        return {"send": "files", "value": ["/x/" + name], "kind": "open file"}

    def test_what_is_said(self):
        self.assertEqual(
            programs.place(self.item("a.pdf"), {"page": 7}), {**self.item("a.pdf"), "page": 7}
        )
        for name, said, want in (
            ("a.odp", {"page": 4}, "on slide 4"),
            ("a.docx", {"page": 9}, "on page 9"),
            ("a.ods", {"page": 2}, "on sheet 2"),
            ("a.xlsx", {"sheet": "Costs {May}"}, "on the sheet “Costs {{May}}”"),
            ("a.py", {"line": 200}, "at line 200"),
        ):
            self.assertIn(want, programs.place(self.item(name), said)["say"])
        for said in ({}, {"page": 1}, {"line": 12}):
            self.assertNotIn("say", programs.place(self.item("a.odt"), said))
        both = programs.place(dict(self.item("a.odt"), say="Not saved."), {"page": 3})["say"]
        self.assertTrue(both.startswith("Not saved. You were"))
        self.assertIsNone(programs.place(None, {"page": 3}))
        from athena import own

        self.assertIn(
            "{May}", own.words(programs.place(self.item("a.xlsx"), {"sheet": "{May}"})["say"])
        )

    def test_gimp(self):
        for t, want in (
            (
                "*cat.xcf-1.0 (RGB color 8-bit gamma integer, GIMP built-in sRGB, 1 layer) 640x400 – GIMP",
                "*cat.xcf - GIMP",
            ),
            ("[cat] (imported)-3.0 (RGB color, x, 1 layer) 640x400 – GIMP", "cat - GIMP"),
            ("notes.txt - Kate", "notes.txt - Kate"),
            ("a-1.0 (x) - Viewer", "a-1.0 (x) - Viewer"),
        ):
            self.assertEqual(programs.drawing(t), want)

    def test_the_line_in_vs_code(self):
        with tempfile.TemporaryDirectory() as d:
            own, pro = Path(d) / "Code", Path(d) / "proj"
            w = own / "User/workspaceStorage/1"
            w.mkdir(parents=True)
            (w / "workspace.json").write_text(json.dumps({"folder": pro.as_uri()}))
            f = pro / "a.py"
            at = lambda n: {"cursorState": [{"position": {"lineNumber": n, "column": 1}}]}
            db = sqlite3.connect(w / "state.vscdb")
            db.execute("create table ItemTable (key text, value text)")

            def put(groups):
                db.execute("delete from ItemTable")
                db.execute(
                    "insert into ItemTable values (?, ?)",
                    (
                        "memento/workbench.editors.files.textFileEditor",
                        json.dumps({"textEditorViewState": [[f.as_uri(), groups]]}),
                    ),
                )
                db.commit()

            put({"0": at(88)})
            self.assertEqual(programs.line(own, str(f)), 88)
            self.assertIsNone(programs.line(own, str(pro / "b.py")))
            self.assertIsNone(programs.line(own, "/elsewhere/a.py"))
            put({"0": at(88), "1": at(3)})
            self.assertIsNone(programs.line(own, str(f)))
            db.close()  # two halves of the window

    def test_a_chat_that_is_not_told(self):
        with mock.patch.object(pick, "inside", lambda *_: {}):
            i = pick.choices({"wm_class": "telegram-desktop", "title": "Mum – (3)"}, [], [])[0]
            self.assertEqual(i["send"], "app")
            self.assertIn("doesn't tell which chat", i["say"])
            self.assertNotIn(
                "say",
                pick.choices({"wm_class": "org.gnome.calculator", "title": "Calculator"}, [], [])[
                    0
                ],
            )

    def test_marked_words_go_along(self):
        i = pick.marked(
            {"send": "link", "value": "https://example.com/a", "kind": "page"},
            {"marked": "the very  words"},
        )
        self.assertEqual(spot.fresh(i), ("https://example.com/a", {"words": "the very words"}))


class Arriving(unittest.TestCase):
    def test_the_persons_own_browser(self):
        with (
            mock.patch.object(bring.shutil, "which", lambda n: "/usr/bin/" + n),
            mock.patch.object(bring.boxed, "SNAP_BIN", Path("/nowhere")),  # see test_boxed
        ):
            for said, first in (
                ("firefox_firefox.desktop", "/usr/bin/firefox"),
                ("microsoft-edge.desktop", "/usr/bin/microsoft-edge"),
                ("google-chrome.desktop", "/usr/bin/google-chrome"),
                ("other.desktop", "/usr/bin/google-chrome"),
            ):
                with mock.patch.object(
                    bring.subprocess, "run", return_value=mock.Mock(stdout=said)
                ):
                    self.assertEqual(
                        (
                            bring.window("https://x.org")[0],
                            bring.window("https://x.org", True)[0],
                            bring.window(chat.COMPOSE)[0],
                        ),
                        (first, "/usr/bin/google-chrome", "/usr/bin/google-chrome"),
                        said,
                    )

    def test_files(self):
        self.assertEqual(parcel.order("/x/notes.md"), ["xdg-open", "/x/notes.md"])
        for f in ("a.py", "a.js", "a.desktop", "a.docm", "a.html"):
            self.assertEqual(parcel.order("/x/" + f), ["xdg-open", "/x"], f)
        with (
            mock.patch.object(parcel.shutil, "which", lambda n: "/usr/bin/" + n),
            mock.patch.object(parcel, "opener", return_value="firefox.desktop"),
        ):
            self.assertEqual(
                parcel.order("/x/a b.pdf", 7),
                ["/usr/bin/firefox", "--new-window", "file:///x/a%20b.pdf#page=7"],
            )


if __name__ == "__main__":
    unittest.main()
